"""
Celery tasks for image conversion.
"""

import io
import os
import subprocess
import tempfile
from typing import Any

from celery import shared_task
from PIL import Image

# Register HEIF support
try:
    import pillow_heif
    pillow_heif.register_heif_opener()
except ImportError:
    pass

# SVG support
try:
    import cairosvg
    CAIROSVG_AVAILABLE = True
except ImportError:
    CAIROSVG_AVAILABLE = False

from app.core.config import get_settings
from app.services.storage import storage_service

settings = get_settings()

# Supported formats and their MIME types
SUPPORTED_FORMATS = {
    "png": {"mime": "image/png", "pillow": "PNG"},
    "jpg": {"mime": "image/jpeg", "pillow": "JPEG"},
    "jpeg": {"mime": "image/jpeg", "pillow": "JPEG"},
    "webp": {"mime": "image/webp", "pillow": "WEBP"},
    "gif": {"mime": "image/gif", "pillow": "GIF"},
    "bmp": {"mime": "image/bmp", "pillow": "BMP"},
    "tiff": {"mime": "image/tiff", "pillow": "TIFF"},
    "heic": {"mime": "image/heic", "pillow": "HEIF"},
    "heif": {"mime": "image/heif", "pillow": "HEIF"},
    "svg": {"mime": "image/svg+xml", "pillow": None},  # Special handling
}


def get_format_info(format_str: str) -> dict | None:
    """Get format information by extension."""
    return SUPPORTED_FORMATS.get(format_str.lower())


def convert_image(
    input_data: bytes,
    output_format: str,
    quality: int = 85,
    resize: tuple[int, int] | None = None,
) -> bytes:
    """
    Convert image data to specified format.

    Args:
        input_data: Raw image bytes
        output_format: Target format (png, jpg, webp, etc.)
        quality: Quality for lossy formats (1-100)
        resize: Optional (width, height) to resize to

    Returns:
        Converted image bytes
    """
    format_info = get_format_info(output_format)
    if not format_info:
        raise ValueError(f"Unsupported output format: {output_format}")

    # Open image
    img = Image.open(io.BytesIO(input_data))

    # Convert to RGB if necessary for JPEG
    if format_info["pillow"] == "JPEG" and img.mode in ("RGBA", "P"):
        # Create white background for transparency
        background = Image.new("RGB", img.size, (255, 255, 255))
        if img.mode == "P":
            img = img.convert("RGBA")
        background.paste(img, mask=img.split()[3] if len(img.split()) == 4 else None)
        img = background
    elif format_info["pillow"] == "JPEG" and img.mode != "RGB":
        img = img.convert("RGB")

    # Resize if requested
    if resize:
        img.thumbnail(resize, Image.Resampling.LANCZOS)

    # Save to buffer
    output_buffer = io.BytesIO()
    save_kwargs = {}

    if format_info["pillow"] in ("JPEG", "WEBP"):
        save_kwargs["quality"] = quality
    if format_info["pillow"] == "PNG":
        save_kwargs["optimize"] = True
    if format_info["pillow"] == "WEBP":
        save_kwargs["method"] = 6  # Best compression

    img.save(output_buffer, format=format_info["pillow"], **save_kwargs)
    output_buffer.seek(0)

    return output_buffer.getvalue()


def convert_svg_to_raster(
    input_data: bytes,
    output_format: str,
    quality: int = 85,
    resize: tuple[int, int] | None = None,
) -> bytes:
    """
    Convert SVG to raster format using CairoSVG.

    Args:
        input_data: SVG file bytes
        output_format: Target format (png, jpg, etc.)
        quality: Quality for lossy formats
        resize: Optional (width, height) to resize to

    Returns:
        Converted image bytes
    """
    if not CAIROSVG_AVAILABLE:
        raise RuntimeError("CairoSVG not available for SVG conversion")

    format_info = get_format_info(output_format)
    if not format_info:
        raise ValueError(f"Unsupported output format: {output_format}")

    # CairoSVG can output PNG directly
    # For other formats, convert to PNG first then use Pillow
    kwargs = {}
    if resize:
        kwargs["output_width"] = resize[0]
        kwargs["output_height"] = resize[1]

    # Convert SVG to PNG bytes
    png_data = cairosvg.svg2png(bytestring=input_data, **kwargs)

    # If target is PNG, we're done
    if output_format.lower() == "png":
        return png_data

    # Otherwise convert PNG to target format using Pillow
    return convert_image(png_data, output_format, quality=quality)


def convert_raster_to_svg(
    input_data: bytes,
    threshold: int = 128,
    turdsize: int = 2,
    alphamax: float = 1.0,
    opttolerance: float = 0.2,
) -> bytes:
    """
    Convert raster image to SVG using Potrace.

    Args:
        input_data: Raster image bytes
        threshold: Threshold for converting to 1-bit (0-255, default 128)
        turdsize: Suppress speckles of up to this size (default 2)
        alphamax: Corner threshold (0=sharp corners, 1.334=smooth, default 1.0)
        opttolerance: Curve optimization tolerance (default 0.2)

    Returns:
        SVG file bytes

    Note: Best results with simple graphics, logos, line art.
          Photos will produce abstract/artistic results.
    """
    # Open image with Pillow
    img = Image.open(io.BytesIO(input_data))

    # Convert to grayscale then to 1-bit bitmap
    img = img.convert("L")  # Grayscale
    img = img.point(lambda x: 0 if x < threshold else 255, "1")  # 1-bit

    # Save as PBM (Potrace input format)
    with tempfile.NamedTemporaryFile(suffix=".pbm", delete=False) as pbm_file:
        img.save(pbm_file, format="PPM")
        pbm_path = pbm_file.name

    # Output SVG path
    svg_path = pbm_path.replace(".pbm", ".svg")

    try:
        # Run potrace
        cmd = [
            "potrace",
            "-s",  # SVG output
            "-t", str(turdsize),
            "-a", str(alphamax),
            "-O", str(opttolerance),
            "-o", svg_path,
            pbm_path,
        ]

        result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)

        if result.returncode != 0:
            raise RuntimeError(f"Potrace failed: {result.stderr}")

        # Read SVG output
        with open(svg_path, "rb") as f:
            return f.read()

    finally:
        # Cleanup temp files
        if os.path.exists(pbm_path):
            os.unlink(pbm_path)
        if os.path.exists(svg_path):
            os.unlink(svg_path)


def is_svg_source(source_key: str, content_type: str | None = None) -> bool:
    """Check if source file is an SVG."""
    if content_type and "svg" in content_type.lower():
        return True
    return source_key.lower().endswith(".svg")


@shared_task(bind=True)
def convert_image_task(
    self,
    source_key: str,
    target_key: str,
    output_format: str,
    quality: int = 85,
    resize: tuple[int, int] | None = None,
    job_id: str | None = None,
    svg_threshold: int = 128,
    svg_turdsize: int = 2,
) -> dict[str, Any]:
    """
    Celery task to convert an image.

    Supports:
    - Raster to raster (PNG, JPG, WEBP, etc.)
    - SVG to raster (using CairoSVG)
    - Raster to SVG (using Potrace - best for logos/graphics)

    Args:
        source_key: S3 key of source image
        target_key: S3 key for converted image
        output_format: Target format
        quality: Quality for lossy formats
        resize: Optional resize dimensions
        job_id: Job ID for progress tracking
        svg_threshold: Threshold for raster-to-SVG conversion (0-255)
        svg_turdsize: Noise suppression for raster-to-SVG

    Returns:
        Dict with result information
    """
    import asyncio

    async def _convert():
        # Update progress
        self.update_state(state="PROGRESS", meta={"stage": "downloading", "progress": 10})

        # Download source image from S3
        # We need to use sync boto3 here since we're in Celery
        import boto3
        from botocore.config import Config as BotoConfig

        s3_client = boto3.client(
            "s3",
            endpoint_url=f"http://{settings.minio_endpoint}",
            aws_access_key_id=settings.minio_access_key,
            aws_secret_access_key=settings.minio_secret_key,
            config=BotoConfig(signature_version="s3v4"),
        )

        # Download to temp file
        with tempfile.NamedTemporaryFile(delete=False) as tmp_input:
            s3_client.download_fileobj(
                settings.minio_bucket,
                source_key,
                tmp_input,
            )
            tmp_input_path = tmp_input.name

        self.update_state(state="PROGRESS", meta={"stage": "converting", "progress": 40})

        try:
            # Read input data
            with open(tmp_input_path, "rb") as f:
                input_data = f.read()

            # Determine conversion type and convert
            is_svg_input = is_svg_source(source_key)
            is_svg_output = output_format.lower() == "svg"

            if is_svg_input and is_svg_output:
                # SVG to SVG - just pass through
                output_data = input_data
            elif is_svg_input:
                # SVG to raster
                output_data = convert_svg_to_raster(
                    input_data,
                    output_format,
                    quality=quality,
                    resize=resize,
                )
            elif is_svg_output:
                # Raster to SVG
                output_data = convert_raster_to_svg(
                    input_data,
                    threshold=svg_threshold,
                    turdsize=svg_turdsize,
                )
            else:
                # Raster to raster
                output_data = convert_image(
                    input_data,
                    output_format,
                    quality=quality,
                    resize=resize,
                )

            self.update_state(state="PROGRESS", meta={"stage": "uploading", "progress": 70})

            # Upload converted image
            format_info = get_format_info(output_format)
            s3_client.put_object(
                Bucket=settings.minio_bucket,
                Key=target_key,
                Body=output_data,
                ContentType=format_info["mime"],
            )

            self.update_state(state="PROGRESS", meta={"stage": "complete", "progress": 100})

            return {
                "success": True,
                "source_key": source_key,
                "target_key": target_key,
                "output_format": output_format,
                "output_size": len(output_data),
            }
        finally:
            # Cleanup temp file
            os.unlink(tmp_input_path)

    return asyncio.get_event_loop().run_until_complete(_convert())


@shared_task(bind=True)
def batch_convert_images_task(
    self,
    conversions: list[dict],
    job_id: str,
) -> dict[str, Any]:
    """
    Celery task to convert multiple images.

    Args:
        conversions: List of conversion specs [{source_key, target_key, output_format, quality}]
        job_id: Job ID for progress tracking

    Returns:
        Dict with results for all conversions
    """
    import asyncio
    import boto3
    from botocore.config import Config as BotoConfig

    results = []
    total = len(conversions)

    s3_client = boto3.client(
        "s3",
        endpoint_url=f"http://{settings.minio_endpoint}",
        aws_access_key_id=settings.minio_access_key,
        aws_secret_access_key=settings.minio_secret_key,
        config=BotoConfig(signature_version="s3v4"),
    )

    for i, conv in enumerate(conversions):
        try:
            progress = int((i / total) * 100)
            self.update_state(
                state="PROGRESS",
                meta={
                    "stage": f"converting {i+1}/{total}",
                    "progress": progress,
                    "current_file": conv.get("source_key"),
                }
            )

            # Download
            with tempfile.NamedTemporaryFile(delete=False) as tmp_input:
                s3_client.download_fileobj(
                    settings.minio_bucket,
                    conv["source_key"],
                    tmp_input,
                )
                tmp_input_path = tmp_input.name

            try:
                # Convert
                with open(tmp_input_path, "rb") as f:
                    input_data = f.read()

                output_data = convert_image(
                    input_data,
                    conv["output_format"],
                    quality=conv.get("quality", 85),
                    resize=conv.get("resize"),
                )

                # Upload
                format_info = get_format_info(conv["output_format"])
                s3_client.put_object(
                    Bucket=settings.minio_bucket,
                    Key=conv["target_key"],
                    Body=output_data,
                    ContentType=format_info["mime"],
                )

                results.append({
                    "success": True,
                    "source_key": conv["source_key"],
                    "target_key": conv["target_key"],
                    "output_size": len(output_data),
                })
            finally:
                os.unlink(tmp_input_path)

        except Exception as e:
            results.append({
                "success": False,
                "source_key": conv.get("source_key"),
                "error": str(e),
            })

    return {
        "job_id": job_id,
        "total": total,
        "successful": sum(1 for r in results if r.get("success")),
        "failed": sum(1 for r in results if not r.get("success")),
        "results": results,
    }
