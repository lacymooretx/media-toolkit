"""
Image conversion API endpoints.
"""

import asyncio
import secrets
from typing import Annotated
from uuid import UUID

from celery.result import AsyncResult
from fastapi import APIRouter, Depends, HTTPException, WebSocket, WebSocketDisconnect, status
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.auth.schemas import UserInfo
from app.services.image_tasks import SUPPORTED_FORMATS, convert_image_task, batch_convert_images_task
from app.services.storage import storage_service
from app.worker import celery_app

router = APIRouter(prefix="/images", tags=["images"])


# Request/Response Models
class ConvertImageRequest(BaseModel):
    """Request to convert a single image."""
    source_key: str = Field(..., description="S3 key of source image")
    output_format: str = Field(..., description="Target format (png, jpg, webp, gif, bmp, tiff, heic, svg)")
    quality: int | None = Field(default=None, description="Quality for lossy formats (1-100)")
    resize_width: int | None = Field(default=None, description="Max width (maintains aspect ratio)")
    resize_height: int | None = Field(default=None, description="Max height (maintains aspect ratio)")
    # SVG-specific options (for raster-to-SVG conversion)
    svg_threshold: int | None = Field(default=None, description="Threshold for B/W conversion (0-255)")
    svg_turdsize: int | None = Field(default=None, description="Suppress speckles up to this size")


class ConvertImageResponse(BaseModel):
    """Response for single image conversion."""
    job_id: str
    status: str
    message: str


class BatchConvertRequest(BaseModel):
    """Request to convert multiple images."""
    conversions: list[ConvertImageRequest] = Field(..., min_length=1, max_length=100)


class JobStatusResponse(BaseModel):
    """Response for job status check."""
    job_id: str
    status: str
    progress: int | None = None
    stage: str | None = None
    result: dict | None = None
    error: str | None = None


class SupportedFormatsResponse(BaseModel):
    """List of supported image formats."""
    formats: list[str]
    details: dict


def generate_output_key(user_id: UUID, source_key: str, output_format: str) -> str:
    """Generate output key for converted image."""
    # Extract filename without extension
    base_name = source_key.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    job_id = secrets.token_hex(8)
    return f"converted/{user_id}/{job_id}/{base_name}.{output_format}"


@router.get("/formats", response_model=SupportedFormatsResponse)
async def get_supported_formats():
    """Get list of supported image formats for conversion."""
    return SupportedFormatsResponse(
        formats=list(SUPPORTED_FORMATS.keys()),
        details={
            fmt: {"mime_type": info["mime"]}
            for fmt, info in SUPPORTED_FORMATS.items()
        }
    )


@router.post("/convert", response_model=ConvertImageResponse)
async def convert_image_endpoint(
    request: ConvertImageRequest,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Convert a single image to another format.

    The conversion runs asynchronously. Use the returned job_id to check status.
    """
    # Validate output format
    if request.output_format.lower() not in SUPPORTED_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported output format: {request.output_format}. Supported: {list(SUPPORTED_FORMATS.keys())}",
        )

    # Check source file exists
    file_exists = await storage_service.file_exists(request.source_key)
    if not file_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source file not found: {request.source_key}",
        )

    # Generate output key
    target_key = generate_output_key(
        current_user.id,
        request.source_key,
        request.output_format.lower(),
    )

    # Build resize tuple if provided
    resize = None
    if request.resize_width or request.resize_height:
        resize = (
            request.resize_width or 10000,
            request.resize_height or 10000,
        )

    # Submit task
    task = convert_image_task.delay(
        source_key=request.source_key,
        target_key=target_key,
        output_format=request.output_format.lower(),
        quality=request.quality or 85,
        resize=resize,
        svg_threshold=request.svg_threshold if request.svg_threshold is not None else 128,
        svg_turdsize=request.svg_turdsize if request.svg_turdsize is not None else 2,
    )

    return ConvertImageResponse(
        job_id=task.id,
        status="submitted",
        message=f"Conversion job submitted. Output will be saved to: {target_key}",
    )


@router.post("/convert/batch", response_model=ConvertImageResponse)
async def batch_convert_images(
    request: BatchConvertRequest,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Convert multiple images in batch.

    All conversions run as a single job. Use the returned job_id to check status.
    """
    conversions = []

    for conv in request.conversions:
        # Validate format
        if conv.output_format.lower() not in SUPPORTED_FORMATS:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported output format: {conv.output_format}",
            )

        # Generate output key
        target_key = generate_output_key(
            current_user.id,
            conv.source_key,
            conv.output_format.lower(),
        )

        # Build resize tuple
        resize = None
        if conv.resize_width or conv.resize_height:
            resize = (conv.resize_width or 10000, conv.resize_height or 10000)

        conversions.append({
            "source_key": conv.source_key,
            "target_key": target_key,
            "output_format": conv.output_format.lower(),
            "quality": conv.quality,
            "resize": resize,
        })

    # Generate job ID
    job_id = secrets.token_hex(16)

    # Submit batch task
    task = batch_convert_images_task.delay(
        conversions=conversions,
        job_id=job_id,
    )

    return ConvertImageResponse(
        job_id=task.id,
        status="submitted",
        message=f"Batch conversion job submitted for {len(conversions)} images",
    )


@router.get("/jobs/{job_id}", response_model=JobStatusResponse)
async def get_job_status(
    job_id: str,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Get the status of a conversion job.
    """
    task = AsyncResult(job_id, app=celery_app)

    if task.state == "PENDING":
        return JobStatusResponse(
            job_id=job_id,
            status="pending",
            progress=0,
            stage="queued",
        )
    elif task.state == "PROGRESS":
        meta = task.info or {}
        return JobStatusResponse(
            job_id=job_id,
            status="processing",
            progress=meta.get("progress", 0),
            stage=meta.get("stage"),
        )
    elif task.state == "SUCCESS":
        return JobStatusResponse(
            job_id=job_id,
            status="completed",
            progress=100,
            stage="complete",
            result=task.result,
        )
    elif task.state == "FAILURE":
        return JobStatusResponse(
            job_id=job_id,
            status="failed",
            error=str(task.info) if task.info else "Unknown error",
        )
    else:
        return JobStatusResponse(
            job_id=job_id,
            status=task.state.lower(),
        )


@router.get("/jobs/{job_id}/download")
async def get_converted_image_url(
    job_id: str,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Get download URL for a completed conversion job.
    """
    task = AsyncResult(job_id, app=celery_app)

    if task.state != "SUCCESS":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Job is not complete. Current status: {task.state}",
        )

    result = task.result
    if not result or not result.get("success"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Job did not complete successfully",
        )

    target_key = result.get("target_key")
    if not target_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No output file key in job result",
        )

    # Generate presigned download URL
    url = await storage_service.get_presigned_download_url(
        key=target_key,
        expires_in=3600,
    )

    return {
        "download_url": url,
        "expires_in": 3600,
        "target_key": target_key,
        "output_size": result.get("output_size"),
    }


@router.websocket("/jobs/{job_id}/progress")
async def websocket_job_progress(
    websocket: WebSocket,
    job_id: str,
):
    """
    WebSocket endpoint for real-time job progress updates.

    Connect to receive progress updates for a conversion job.
    Messages are JSON: {"status": "...", "progress": 0-100, "stage": "..."}
    """
    await websocket.accept()

    try:
        last_state = None
        last_progress = None

        while True:
            task = AsyncResult(job_id, app=celery_app)

            # Build status message
            if task.state == "PENDING":
                msg = {"status": "pending", "progress": 0, "stage": "queued"}
            elif task.state == "PROGRESS":
                meta = task.info or {}
                msg = {
                    "status": "processing",
                    "progress": meta.get("progress", 0),
                    "stage": meta.get("stage"),
                    "current_file": meta.get("current_file"),
                }
            elif task.state == "SUCCESS":
                msg = {
                    "status": "completed",
                    "progress": 100,
                    "stage": "complete",
                    "result": task.result,
                }
                await websocket.send_json(msg)
                break
            elif task.state == "FAILURE":
                msg = {
                    "status": "failed",
                    "error": str(task.info) if task.info else "Unknown error",
                }
                await websocket.send_json(msg)
                break
            else:
                msg = {"status": task.state.lower()}

            # Only send if state or progress changed
            current_progress = msg.get("progress")
            if task.state != last_state or current_progress != last_progress:
                await websocket.send_json(msg)
                last_state = task.state
                last_progress = current_progress

            # Poll every 500ms
            await asyncio.sleep(0.5)

    except WebSocketDisconnect:
        pass
    except Exception as e:
        try:
            await websocket.send_json({"error": str(e)})
        except Exception:
            pass
