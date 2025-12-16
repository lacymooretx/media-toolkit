"""
AI image generation and editing Celery tasks.

Uses Google Gemini API for image generation and editing.
"""

import base64
import io
import time
from uuid import UUID

from PIL import Image
from celery import current_task
import google.generativeai as genai

from app.core.config import get_settings
from app.services.storage import storage_service
from app.worker import celery_app

settings = get_settings()


async def _log_ai_usage(
    user_id: str,
    operation_type: str,
    model: str,
    prompt: str | None,
    success: bool,
    error_message: str | None,
    output_width: int | None,
    output_height: int | None,
    output_size: int | None,
    processing_time_ms: int | None,
    output_storage_key: str | None,
    metadata: dict | None = None,
):
    """Log AI usage to database. Called from within tasks."""
    from app.services.usage_service import log_ai_usage
    from app.models.usage import OperationType

    await log_ai_usage(
        user_id=UUID(user_id),
        operation_type=operation_type,
        model=model,
        prompt=prompt,
        success=success,
        error_message=error_message,
        output_width=output_width,
        output_height=output_height,
        output_size=output_size,
        processing_time_ms=processing_time_ms,
        output_storage_key=output_storage_key,
        metadata=metadata,
    )

# Style presets for image generation
STYLE_PRESETS = {
    "photorealistic": "Create a photorealistic image with natural lighting and realistic details",
    "digital_art": "Create digital artwork with vibrant colors and clean lines",
    "oil_painting": "Create an oil painting style image with visible brushstrokes and rich textures",
    "watercolor": "Create a watercolor style image with soft edges and flowing colors",
    "sketch": "Create a pencil sketch style image with detailed linework",
    "anime": "Create an anime/manga style illustration",
    "3d_render": "Create a 3D rendered image with realistic materials and lighting",
    "pixel_art": "Create pixel art style image with retro gaming aesthetics",
    "minimalist": "Create a minimalist image with simple shapes and limited colors",
    "vintage": "Create a vintage/retro style image with muted colors and film grain",
}

# Aspect ratio presets
ASPECT_RATIOS = {
    "square": (1024, 1024),
    "landscape": (1536, 1024),
    "portrait": (1024, 1536),
    "wide": (1792, 1024),
    "tall": (1024, 1792),
}


def update_progress(stage: str, progress: int, **kwargs):
    """Update task progress for WebSocket clients."""
    current_task.update_state(
        state="PROGRESS",
        meta={"stage": stage, "progress": progress, **kwargs},
    )


def configure_gemini():
    """Configure Gemini API client."""
    if not settings.gemini_api_key:
        raise RuntimeError("GEMINI_API_KEY not configured")
    genai.configure(api_key=settings.gemini_api_key)


def extract_image_from_response(response) -> bytes | None:
    """Extract image bytes from Gemini response."""
    for part in response.parts:
        if hasattr(part, 'inline_data') and part.inline_data:
            if part.inline_data.mime_type.startswith('image/'):
                return base64.b64decode(part.inline_data.data)
    return None


@celery_app.task(bind=True, name="ai.generate_image")
def generate_image_task(
    self,
    prompt: str,
    target_key: str,
    user_id: str | None = None,
    style: str | None = None,
    aspect_ratio: str = "square",
    negative_prompt: str | None = None,
) -> dict:
    """
    Generate an image from a text prompt using Gemini.

    Args:
        prompt: Text description of the image to generate
        target_key: S3 key for output image
        user_id: User ID for usage tracking
        style: Style preset (photorealistic, digital_art, etc.)
        aspect_ratio: Output aspect ratio (square, landscape, portrait, wide, tall)
        negative_prompt: What to avoid in the image

    Returns:
        Dict with success status and output info
    """
    import asyncio
    from app.models.usage import OperationType

    start_time = time.time()

    async def _generate():
        update_progress("initializing", 10)

        configure_gemini()

        # Build the full prompt
        full_prompt = prompt
        if style and style in STYLE_PRESETS:
            full_prompt = f"{STYLE_PRESETS[style]}. {prompt}"
        if negative_prompt:
            full_prompt = f"{full_prompt}. Avoid: {negative_prompt}"

        # Get target dimensions
        width, height = ASPECT_RATIOS.get(aspect_ratio, ASPECT_RATIOS["square"])

        update_progress("generating", 30, prompt=prompt[:100])

        # Generate image using Gemini
        model = genai.GenerativeModel(settings.gemini_model)

        response = model.generate_content(
            f"Generate an image: {full_prompt}. The image should be {width}x{height} pixels.",
            generation_config=genai.GenerationConfig(
                response_mime_type="image/png",
            ),
        )

        update_progress("processing", 70)

        # Extract image from response
        image_data = extract_image_from_response(response)

        if not image_data:
            # Fallback: check if response has image in different format
            if hasattr(response, 'candidates') and response.candidates:
                for candidate in response.candidates:
                    if hasattr(candidate, 'content') and candidate.content:
                        for part in candidate.content.parts:
                            if hasattr(part, 'inline_data') and part.inline_data:
                                image_data = base64.b64decode(part.inline_data.data)
                                break

        if not image_data:
            processing_time_ms = int((time.time() - start_time) * 1000)
            # Log failed attempt
            if user_id:
                await _log_ai_usage(
                    user_id=user_id,
                    operation_type=OperationType.AI_GENERATE,
                    model=settings.gemini_model,
                    prompt=prompt,
                    success=False,
                    error_message="No image generated in response",
                    output_width=None,
                    output_height=None,
                    output_size=None,
                    processing_time_ms=processing_time_ms,
                    output_storage_key=None,
                    metadata={"style": style, "aspect_ratio": aspect_ratio},
                )
            return {
                "success": False,
                "error": "No image generated in response",
                "response_text": response.text if hasattr(response, 'text') else None,
            }

        # Resize to target dimensions if needed
        img = Image.open(io.BytesIO(image_data))
        if img.size != (width, height):
            img = img.resize((width, height), Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            img.save(buffer, format="PNG")
            image_data = buffer.getvalue()

        update_progress("uploading", 90)

        # Upload to storage
        await storage_service.upload_file(
            key=target_key,
            data=image_data,
            content_type="image/png",
        )

        update_progress("complete", 100)

        processing_time_ms = int((time.time() - start_time) * 1000)

        # Log successful generation
        if user_id:
            await _log_ai_usage(
                user_id=user_id,
                operation_type=OperationType.AI_GENERATE,
                model=settings.gemini_model,
                prompt=prompt,
                success=True,
                error_message=None,
                output_width=width,
                output_height=height,
                output_size=len(image_data),
                processing_time_ms=processing_time_ms,
                output_storage_key=target_key,
                metadata={"style": style, "aspect_ratio": aspect_ratio},
            )

        return {
            "success": True,
            "target_key": target_key,
            "output_size": len(image_data),
            "width": width,
            "height": height,
            "style": style,
            "prompt": prompt,
        }

    return asyncio.get_event_loop().run_until_complete(_generate())


@celery_app.task(bind=True, name="ai.edit_image")
def edit_image_task(
    self,
    source_key: str,
    target_key: str,
    edit_prompt: str,
    user_id: str | None = None,
    mask_key: str | None = None,
) -> dict:
    """
    Edit an existing image using Gemini.

    Args:
        source_key: S3 key of source image
        target_key: S3 key for output image
        edit_prompt: Description of the edit to make
        user_id: User ID for usage tracking
        mask_key: Optional S3 key of mask image (white = edit area)

    Returns:
        Dict with success status and output info
    """
    import asyncio
    from app.models.usage import OperationType

    start_time = time.time()

    async def _edit():
        update_progress("downloading", 10)

        configure_gemini()

        # Download source image
        image_data = await storage_service.download_file(source_key)
        source_image = Image.open(io.BytesIO(image_data))

        # Download mask if provided
        mask_image = None
        if mask_key:
            mask_data = await storage_service.download_file(mask_key)
            mask_image = Image.open(io.BytesIO(mask_data))

        update_progress("processing", 30)

        # Convert image to base64 for Gemini
        buffer = io.BytesIO()
        source_image.save(buffer, format="PNG")
        image_b64 = base64.b64encode(buffer.getvalue()).decode()

        # Build edit request
        model = genai.GenerativeModel(settings.gemini_model)

        # Create image part for Gemini
        image_part = {
            "mime_type": "image/png",
            "data": image_b64,
        }

        update_progress("editing", 50)

        prompt_text = f"Edit this image: {edit_prompt}. Return the edited image."

        response = model.generate_content(
            [prompt_text, image_part],
            generation_config=genai.GenerationConfig(
                response_mime_type="image/png",
            ),
        )

        update_progress("extracting", 70)

        # Extract edited image
        edited_data = extract_image_from_response(response)

        if not edited_data:
            processing_time_ms = int((time.time() - start_time) * 1000)
            if user_id:
                await _log_ai_usage(
                    user_id=user_id,
                    operation_type=OperationType.AI_EDIT,
                    model=settings.gemini_model,
                    prompt=edit_prompt,
                    success=False,
                    error_message="No edited image in response",
                    output_width=None,
                    output_height=None,
                    output_size=None,
                    processing_time_ms=processing_time_ms,
                    output_storage_key=None,
                )
            return {
                "success": False,
                "error": "No edited image in response",
            }

        # Ensure same dimensions as source
        edited_img = Image.open(io.BytesIO(edited_data))
        if edited_img.size != source_image.size:
            edited_img = edited_img.resize(source_image.size, Image.Resampling.LANCZOS)
            buffer = io.BytesIO()
            edited_img.save(buffer, format="PNG")
            edited_data = buffer.getvalue()

        update_progress("uploading", 90)

        # Upload result
        await storage_service.upload_file(
            key=target_key,
            data=edited_data,
            content_type="image/png",
        )

        update_progress("complete", 100)

        processing_time_ms = int((time.time() - start_time) * 1000)

        if user_id:
            await _log_ai_usage(
                user_id=user_id,
                operation_type=OperationType.AI_EDIT,
                model=settings.gemini_model,
                prompt=edit_prompt,
                success=True,
                error_message=None,
                output_width=source_image.size[0],
                output_height=source_image.size[1],
                output_size=len(edited_data),
                processing_time_ms=processing_time_ms,
                output_storage_key=target_key,
            )

        return {
            "success": True,
            "target_key": target_key,
            "output_size": len(edited_data),
            "width": source_image.size[0],
            "height": source_image.size[1],
            "edit_prompt": edit_prompt,
        }

    return asyncio.get_event_loop().run_until_complete(_edit())


@celery_app.task(bind=True, name="ai.remove_background")
def remove_background_task(
    self,
    source_key: str,
    target_key: str,
    user_id: str | None = None,
) -> dict:
    """
    Remove background from an image using Gemini.

    Args:
        source_key: S3 key of source image
        target_key: S3 key for output image (transparent PNG)
        user_id: User ID for usage tracking

    Returns:
        Dict with success status and output info
    """
    import asyncio
    from app.models.usage import OperationType

    start_time = time.time()

    async def _remove_bg():
        update_progress("downloading", 10)

        configure_gemini()

        # Download source image
        image_data = await storage_service.download_file(source_key)
        source_image = Image.open(io.BytesIO(image_data))

        update_progress("processing", 30)

        # Convert to base64
        buffer = io.BytesIO()
        source_image.save(buffer, format="PNG")
        image_b64 = base64.b64encode(buffer.getvalue()).decode()

        image_part = {
            "mime_type": "image/png",
            "data": image_b64,
        }

        model = genai.GenerativeModel(settings.gemini_model)

        update_progress("removing_background", 50)

        response = model.generate_content(
            [
                "Remove the background from this image. Keep only the main subject(s) and make the background completely transparent. Return the image as PNG with transparency.",
                image_part,
            ],
            generation_config=genai.GenerationConfig(
                response_mime_type="image/png",
            ),
        )

        update_progress("extracting", 70)

        result_data = extract_image_from_response(response)

        if not result_data:
            processing_time_ms = int((time.time() - start_time) * 1000)
            if user_id:
                await _log_ai_usage(
                    user_id=user_id,
                    operation_type=OperationType.AI_REMOVE_BG,
                    model=settings.gemini_model,
                    prompt="Remove background",
                    success=False,
                    error_message="No result image in response",
                    output_width=None,
                    output_height=None,
                    output_size=None,
                    processing_time_ms=processing_time_ms,
                    output_storage_key=None,
                )
            return {
                "success": False,
                "error": "No result image in response",
            }

        # Ensure RGBA mode for transparency
        result_img = Image.open(io.BytesIO(result_data))
        if result_img.mode != "RGBA":
            result_img = result_img.convert("RGBA")

        # Resize to match source
        if result_img.size != source_image.size:
            result_img = result_img.resize(source_image.size, Image.Resampling.LANCZOS)

        buffer = io.BytesIO()
        result_img.save(buffer, format="PNG")
        result_data = buffer.getvalue()

        update_progress("uploading", 90)

        # Upload result
        await storage_service.upload_file(
            key=target_key,
            data=result_data,
            content_type="image/png",
        )

        update_progress("complete", 100)

        processing_time_ms = int((time.time() - start_time) * 1000)

        if user_id:
            await _log_ai_usage(
                user_id=user_id,
                operation_type=OperationType.AI_REMOVE_BG,
                model=settings.gemini_model,
                prompt="Remove background",
                success=True,
                error_message=None,
                output_width=source_image.size[0],
                output_height=source_image.size[1],
                output_size=len(result_data),
                processing_time_ms=processing_time_ms,
                output_storage_key=target_key,
            )

        return {
            "success": True,
            "target_key": target_key,
            "output_size": len(result_data),
            "width": source_image.size[0],
            "height": source_image.size[1],
        }

    return asyncio.get_event_loop().run_until_complete(_remove_bg())


@celery_app.task(bind=True, name="ai.describe_image")
def describe_image_task(
    self,
    source_key: str,
    user_id: str | None = None,
) -> dict:
    """
    Get AI description of an image using Gemini.

    Args:
        source_key: S3 key of source image
        user_id: User ID for usage tracking

    Returns:
        Dict with description and tags
    """
    import asyncio
    from app.models.usage import OperationType

    start_time = time.time()

    async def _describe():
        update_progress("downloading", 20)

        configure_gemini()

        # Download source image
        image_data = await storage_service.download_file(source_key)
        source_image = Image.open(io.BytesIO(image_data))

        update_progress("analyzing", 50)

        # Convert to base64
        buffer = io.BytesIO()
        source_image.save(buffer, format="PNG")
        image_b64 = base64.b64encode(buffer.getvalue()).decode()

        image_part = {
            "mime_type": "image/png",
            "data": image_b64,
        }

        model = genai.GenerativeModel(settings.gemini_model)

        response = model.generate_content(
            [
                """Analyze this image and provide:
1. A detailed description (2-3 sentences)
2. A list of 5-10 relevant tags/keywords
3. The dominant colors
4. The mood/atmosphere

Format your response as:
DESCRIPTION: [your description]
TAGS: [comma-separated tags]
COLORS: [comma-separated colors]
MOOD: [mood description]""",
                image_part,
            ],
        )

        update_progress("complete", 100)

        # Parse response
        text = response.text if hasattr(response, 'text') else str(response)

        result = {
            "success": True,
            "source_key": source_key,
            "width": source_image.size[0],
            "height": source_image.size[1],
            "analysis": text,
        }

        # Try to parse structured data
        lines = text.strip().split('\n')
        for line in lines:
            if line.startswith("DESCRIPTION:"):
                result["description"] = line.replace("DESCRIPTION:", "").strip()
            elif line.startswith("TAGS:"):
                tags_str = line.replace("TAGS:", "").strip()
                result["tags"] = [t.strip() for t in tags_str.split(",")]
            elif line.startswith("COLORS:"):
                colors_str = line.replace("COLORS:", "").strip()
                result["colors"] = [c.strip() for c in colors_str.split(",")]
            elif line.startswith("MOOD:"):
                result["mood"] = line.replace("MOOD:", "").strip()

        processing_time_ms = int((time.time() - start_time) * 1000)

        if user_id:
            await _log_ai_usage(
                user_id=user_id,
                operation_type=OperationType.AI_DESCRIBE,
                model=settings.gemini_model,
                prompt="Describe image",
                success=True,
                error_message=None,
                output_width=source_image.size[0],
                output_height=source_image.size[1],
                output_size=None,
                processing_time_ms=processing_time_ms,
                output_storage_key=None,
                metadata={"description": result.get("description", "")[:200]},
            )

        return result

    return asyncio.get_event_loop().run_until_complete(_describe())
