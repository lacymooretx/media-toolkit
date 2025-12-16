"""
AI image generation and editing API endpoints.

Uses Google Gemini API for image generation, editing, and analysis.
"""

import secrets
from typing import Annotated
from uuid import UUID

from celery.result import AsyncResult
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.auth.schemas import UserInfo
from app.core.config import get_settings
from app.services.ai_tasks import (
    STYLE_PRESETS,
    ASPECT_RATIOS,
    generate_image_task,
    edit_image_task,
    remove_background_task,
    describe_image_task,
)
from app.services.storage import storage_service
from app.worker import celery_app

router = APIRouter(prefix="/ai", tags=["ai"])
settings = get_settings()


# Request/Response Models
class GenerateImageRequest(BaseModel):
    """Request to generate an image from text."""
    prompt: str = Field(
        ...,
        min_length=3,
        max_length=2000,
        description="Text description of the image to generate",
    )
    style: str | None = Field(
        default=None,
        description="Style preset (photorealistic, digital_art, oil_painting, etc.)",
    )
    aspect_ratio: str = Field(
        default="square",
        description="Output aspect ratio (square, landscape, portrait, wide, tall)",
    )
    negative_prompt: str | None = Field(
        default=None,
        max_length=500,
        description="What to avoid in the generated image",
    )


class EditImageRequest(BaseModel):
    """Request to edit an existing image."""
    source_key: str = Field(..., description="S3 key of source image to edit")
    edit_prompt: str = Field(
        ...,
        min_length=3,
        max_length=1000,
        description="Description of the edit to make",
    )
    mask_key: str | None = Field(
        default=None,
        description="S3 key of mask image (white = edit area)",
    )


class RemoveBackgroundRequest(BaseModel):
    """Request to remove background from an image."""
    source_key: str = Field(..., description="S3 key of source image")


class DescribeImageRequest(BaseModel):
    """Request to get AI description of an image."""
    source_key: str = Field(..., description="S3 key of source image")


class AIJobResponse(BaseModel):
    """Response for AI job submission."""
    job_id: str
    status: str
    message: str


class AIJobStatusResponse(BaseModel):
    """Response for job status check."""
    job_id: str
    status: str
    progress: int | None = None
    stage: str | None = None
    result: dict | None = None
    error: str | None = None


class StylesAndOptionsResponse(BaseModel):
    """List of available styles and options."""
    styles: dict[str, str]
    aspect_ratios: list[str]
    api_configured: bool


def generate_output_key(user_id: UUID, prefix: str, suffix: str = ".png") -> str:
    """Generate output key for AI operations."""
    job_id = secrets.token_hex(8)
    return f"ai/{user_id}/{job_id}/{prefix}{suffix}"


@router.get("/options", response_model=StylesAndOptionsResponse)
async def get_styles_and_options():
    """Get available style presets and aspect ratios."""
    return StylesAndOptionsResponse(
        styles=STYLE_PRESETS,
        aspect_ratios=list(ASPECT_RATIOS.keys()),
        api_configured=bool(settings.gemini_api_key),
    )


@router.post("/generate", response_model=AIJobResponse)
async def generate_image_endpoint(
    request: GenerateImageRequest,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Generate an image from a text description.

    Uses Google Gemini to create images based on your prompt.
    Optionally apply style presets and choose aspect ratio.
    The generation runs asynchronously. Use the returned job_id to check status.
    """
    # Check API key configured
    if not settings.gemini_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI image generation not configured. GEMINI_API_KEY required.",
        )

    # Validate style if provided
    if request.style and request.style not in STYLE_PRESETS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown style: {request.style}. Available: {list(STYLE_PRESETS.keys())}",
        )

    # Validate aspect ratio
    if request.aspect_ratio not in ASPECT_RATIOS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown aspect ratio: {request.aspect_ratio}. Available: {list(ASPECT_RATIOS.keys())}",
        )

    # Generate output key
    target_key = generate_output_key(current_user.id, "generated")

    # Submit task
    task = generate_image_task.delay(
        prompt=request.prompt,
        target_key=target_key,
        user_id=str(current_user.id),
        style=request.style,
        aspect_ratio=request.aspect_ratio,
        negative_prompt=request.negative_prompt,
    )

    return AIJobResponse(
        job_id=task.id,
        status="submitted",
        message=f"Image generation job submitted. Output: {target_key}",
    )


@router.post("/edit", response_model=AIJobResponse)
async def edit_image_endpoint(
    request: EditImageRequest,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Edit an existing image using AI.

    Describe the changes you want to make, and Gemini will apply them.
    Optionally provide a mask to limit edits to specific areas.
    The edit runs asynchronously. Use the returned job_id to check status.
    """
    if not settings.gemini_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI image editing not configured. GEMINI_API_KEY required.",
        )

    # Verify source file exists
    file_exists = await storage_service.file_exists(request.source_key)
    if not file_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source file not found: {request.source_key}",
        )

    # Verify mask if provided
    if request.mask_key:
        mask_exists = await storage_service.file_exists(request.mask_key)
        if not mask_exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Mask file not found: {request.mask_key}",
            )

    # Generate output key
    target_key = generate_output_key(current_user.id, "edited")

    # Submit task
    task = edit_image_task.delay(
        source_key=request.source_key,
        target_key=target_key,
        edit_prompt=request.edit_prompt,
        user_id=str(current_user.id),
        mask_key=request.mask_key,
    )

    return AIJobResponse(
        job_id=task.id,
        status="submitted",
        message=f"Image edit job submitted. Output: {target_key}",
    )


@router.post("/remove-background", response_model=AIJobResponse)
async def remove_background_endpoint(
    request: RemoveBackgroundRequest,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Remove the background from an image.

    Uses AI to identify the main subject and make the background transparent.
    Returns a PNG with transparency.
    The operation runs asynchronously. Use the returned job_id to check status.
    """
    if not settings.gemini_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI background removal not configured. GEMINI_API_KEY required.",
        )

    # Verify source file exists
    file_exists = await storage_service.file_exists(request.source_key)
    if not file_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source file not found: {request.source_key}",
        )

    # Generate output key
    target_key = generate_output_key(current_user.id, "nobg")

    # Submit task
    task = remove_background_task.delay(
        source_key=request.source_key,
        target_key=target_key,
        user_id=str(current_user.id),
    )

    return AIJobResponse(
        job_id=task.id,
        status="submitted",
        message=f"Background removal job submitted. Output: {target_key}",
    )


@router.post("/describe", response_model=AIJobStatusResponse)
async def describe_image_endpoint(
    request: DescribeImageRequest,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Get AI-generated description and analysis of an image.

    Returns a detailed description, tags, dominant colors, and mood/atmosphere.
    """
    if not settings.gemini_api_key:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="AI image description not configured. GEMINI_API_KEY required.",
        )

    # Verify source file exists
    file_exists = await storage_service.file_exists(request.source_key)
    if not file_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source file not found: {request.source_key}",
        )

    # Submit task
    task = describe_image_task.delay(
        source_key=request.source_key,
        user_id=str(current_user.id),
    )

    return AIJobStatusResponse(
        job_id=task.id,
        status="submitted",
        stage="queued",
    )


@router.get("/jobs/{job_id}", response_model=AIJobStatusResponse)
async def get_job_status(
    job_id: str,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Get the status of an AI processing job.
    """
    task = AsyncResult(job_id, app=celery_app)

    if task.state == "PENDING":
        return AIJobStatusResponse(
            job_id=job_id,
            status="pending",
            progress=0,
            stage="queued",
        )
    elif task.state == "PROGRESS":
        meta = task.info or {}
        return AIJobStatusResponse(
            job_id=job_id,
            status="processing",
            progress=meta.get("progress", 0),
            stage=meta.get("stage"),
        )
    elif task.state == "SUCCESS":
        return AIJobStatusResponse(
            job_id=job_id,
            status="completed",
            progress=100,
            stage="complete",
            result=task.result,
        )
    elif task.state == "FAILURE":
        return AIJobStatusResponse(
            job_id=job_id,
            status="failed",
            error=str(task.info) if task.info else "Unknown error",
        )
    else:
        return AIJobStatusResponse(
            job_id=job_id,
            status=task.state.lower(),
        )


@router.get("/jobs/{job_id}/download")
async def get_output_download_url(
    job_id: str,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Get download URL for a completed AI job.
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
            detail=result.get("error", "Job did not complete successfully"),
        )

    target_key = result.get("target_key")
    if not target_key:
        # This might be a describe job without output file
        return {
            "result": result,
            "message": "This job type does not produce a downloadable file",
        }

    url = await storage_service.get_presigned_download_url(
        key=target_key,
        expires_in=3600,
    )

    return {
        "download_url": url,
        "expires_in": 3600,
        "target_key": target_key,
        "output_size": result.get("output_size"),
        "width": result.get("width"),
        "height": result.get("height"),
    }
