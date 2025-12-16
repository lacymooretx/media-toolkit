"""
Video/Audio processing API endpoints.

Supports: audio extraction, video splitting, video compression.
"""

import secrets
from typing import Annotated
from uuid import UUID

from celery.result import AsyncResult
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.auth.schemas import UserInfo
from app.services.video_tasks import (
    AUDIO_FORMATS,
    COMPRESSION_PRESETS,
    extract_audio_task,
    split_video_task,
    compress_video_task,
    get_video_info_task,
)
from app.services.storage import storage_service
from app.worker import celery_app

router = APIRouter(prefix="/videos", tags=["videos"])


# Request/Response Models
class ExtractAudioRequest(BaseModel):
    """Request to extract audio from video."""
    source_key: str = Field(..., description="S3 key of source video")
    audio_format: str = Field(
        default="mp3",
        description="Output audio format (mp3, aac, wav, flac, ogg)",
    )
    bitrate: str = Field(
        default="192k",
        description="Audio bitrate (e.g., 128k, 192k, 320k)",
    )


class SplitVideoRequest(BaseModel):
    """Request to split video into parts."""
    source_key: str = Field(..., description="S3 key of source video")
    num_parts: int = Field(
        ...,
        ge=2,
        le=100,
        description="Number of equal parts to split into",
    )


class CompressVideoRequest(BaseModel):
    """Request to compress video."""
    source_key: str = Field(..., description="S3 key of source video")
    preset: str = Field(
        default="medium",
        description="Compression preset (ultrafast, fast, medium, slow, veryslow)",
    )
    target_size_mb: int | None = Field(
        default=None,
        ge=1,
        le=10000,
        description="Target file size in MB (optional, overrides preset quality)",
    )
    max_width: int | None = Field(
        default=None,
        ge=100,
        le=7680,
        description="Maximum width in pixels (maintains aspect ratio)",
    )
    max_height: int | None = Field(
        default=None,
        ge=100,
        le=4320,
        description="Maximum height in pixels (maintains aspect ratio)",
    )


class VideoInfoRequest(BaseModel):
    """Request to get video info."""
    source_key: str = Field(..., description="S3 key of source video")


class VideoJobResponse(BaseModel):
    """Response for video job submission."""
    job_id: str
    status: str
    message: str


class VideoJobStatusResponse(BaseModel):
    """Response for job status check."""
    job_id: str
    status: str
    progress: int | None = None
    stage: str | None = None
    result: dict | None = None
    error: str | None = None


class SupportedFormatsResponse(BaseModel):
    """List of supported formats and presets."""
    audio_formats: list[str]
    compression_presets: list[str]


def generate_output_key(user_id: UUID, prefix: str, suffix: str = "") -> str:
    """Generate output key for video operations."""
    job_id = secrets.token_hex(8)
    return f"video/{user_id}/{job_id}/{prefix}{suffix}"


@router.get("/formats", response_model=SupportedFormatsResponse)
async def get_supported_formats():
    """Get list of supported audio formats and compression presets."""
    return SupportedFormatsResponse(
        audio_formats=list(AUDIO_FORMATS.keys()),
        compression_presets=list(COMPRESSION_PRESETS.keys()),
    )


@router.post("/extract-audio", response_model=VideoJobResponse)
async def extract_audio_endpoint(
    request: ExtractAudioRequest,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Extract audio track from a video file.

    Supports MP3, AAC, WAV, FLAC, and OGG output formats.
    The extraction runs asynchronously. Use the returned job_id to check status.
    """
    # Validate audio format
    if request.audio_format.lower() not in AUDIO_FORMATS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported audio format: {request.audio_format}. Supported: {list(AUDIO_FORMATS.keys())}",
        )

    # Verify source file exists
    file_exists = await storage_service.file_exists(request.source_key)
    if not file_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source file not found: {request.source_key}",
        )

    # Generate output key
    ext = AUDIO_FORMATS[request.audio_format.lower()]["ext"]
    target_key = generate_output_key(current_user.id, "audio", f".{ext}")

    # Submit task
    task = extract_audio_task.delay(
        source_key=request.source_key,
        target_key=target_key,
        audio_format=request.audio_format.lower(),
        bitrate=request.bitrate,
    )

    return VideoJobResponse(
        job_id=task.id,
        status="submitted",
        message=f"Audio extraction job submitted. Output: {target_key}",
    )


@router.post("/split", response_model=VideoJobResponse)
async def split_video_endpoint(
    request: SplitVideoRequest,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Split a video into equal parts.

    Uses stream copy for fast splitting without re-encoding.
    The split runs asynchronously. Use the returned job_id to check status.
    """
    # Verify source file exists
    file_exists = await storage_service.file_exists(request.source_key)
    if not file_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source file not found: {request.source_key}",
        )

    # Generate output key prefix
    target_key_prefix = generate_output_key(current_user.id, "split/")

    # Submit task
    task = split_video_task.delay(
        source_key=request.source_key,
        target_key_prefix=target_key_prefix,
        num_parts=request.num_parts,
    )

    return VideoJobResponse(
        job_id=task.id,
        status="submitted",
        message=f"Video split job submitted for {request.num_parts} parts.",
    )


@router.post("/compress", response_model=VideoJobResponse)
async def compress_video_endpoint(
    request: CompressVideoRequest,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Compress a video with quality/size options.

    Presets control quality vs speed tradeoff:
    - ultrafast: Fastest encoding, larger file
    - fast: Good balance for quick results
    - medium: Default, good quality/size balance
    - slow: Better compression, slower
    - veryslow: Best compression, slowest

    Optionally specify target_size_mb to aim for a specific file size.
    The compression runs asynchronously. Use the returned job_id to check status.
    """
    # Validate preset
    if request.preset.lower() not in COMPRESSION_PRESETS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported preset: {request.preset}. Supported: {list(COMPRESSION_PRESETS.keys())}",
        )

    # Verify source file exists
    file_exists = await storage_service.file_exists(request.source_key)
    if not file_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source file not found: {request.source_key}",
        )

    # Generate output key
    target_key = generate_output_key(current_user.id, "compressed", ".mp4")

    # Submit task
    task = compress_video_task.delay(
        source_key=request.source_key,
        target_key=target_key,
        preset=request.preset.lower(),
        target_size_mb=request.target_size_mb,
        max_width=request.max_width,
        max_height=request.max_height,
    )

    return VideoJobResponse(
        job_id=task.id,
        status="submitted",
        message=f"Video compression job submitted. Output: {target_key}",
    )


@router.post("/info", response_model=VideoJobStatusResponse)
async def get_video_info_endpoint(
    request: VideoInfoRequest,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Get metadata from a video file.

    Returns duration, resolution, codecs, bitrate, and other technical details.
    """
    # Verify source file exists
    file_exists = await storage_service.file_exists(request.source_key)
    if not file_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source file not found: {request.source_key}",
        )

    # Submit task
    task = get_video_info_task.delay(
        source_key=request.source_key,
    )

    return VideoJobStatusResponse(
        job_id=task.id,
        status="submitted",
        stage="queued",
    )


@router.get("/jobs/{job_id}", response_model=VideoJobStatusResponse)
async def get_job_status(
    job_id: str,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Get the status of a video processing job.
    """
    task = AsyncResult(job_id, app=celery_app)

    if task.state == "PENDING":
        return VideoJobStatusResponse(
            job_id=job_id,
            status="pending",
            progress=0,
            stage="queued",
        )
    elif task.state == "PROGRESS":
        meta = task.info or {}
        return VideoJobStatusResponse(
            job_id=job_id,
            status="processing",
            progress=meta.get("progress", 0),
            stage=meta.get("stage"),
        )
    elif task.state == "SUCCESS":
        return VideoJobStatusResponse(
            job_id=job_id,
            status="completed",
            progress=100,
            stage="complete",
            result=task.result,
        )
    elif task.state == "FAILURE":
        return VideoJobStatusResponse(
            job_id=job_id,
            status="failed",
            error=str(task.info) if task.info else "Unknown error",
        )
    else:
        return VideoJobStatusResponse(
            job_id=job_id,
            status=task.state.lower(),
        )


@router.get("/jobs/{job_id}/download")
async def get_output_download_url(
    job_id: str,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Get download URL for a completed video job.

    For split jobs, returns multiple download URLs (one per part).
    For other jobs, returns a single download URL.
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

    # Handle split jobs (multiple outputs)
    if "outputs" in result:
        downloads = []
        for output in result["outputs"]:
            url = await storage_service.get_presigned_download_url(
                key=output["key"],
                expires_in=3600,
            )
            downloads.append({
                "download_url": url,
                "key": output["key"],
                "part": output["part"],
                "start_time": output["start_time"],
                "duration": output["duration"],
                "size": output["size"],
            })
        return {
            "downloads": downloads,
            "expires_in": 3600,
            "source_duration": result.get("source_duration"),
            "num_parts": result.get("num_parts"),
        }

    # Handle single output jobs (extract, compress)
    target_key = result.get("target_key")
    if not target_key:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No output file key in job result",
        )

    url = await storage_service.get_presigned_download_url(
        key=target_key,
        expires_in=3600,
    )

    response = {
        "download_url": url,
        "expires_in": 3600,
        "target_key": target_key,
        "output_size": result.get("output_size"),
    }

    # Add format-specific info
    if "format" in result:  # Audio extraction
        response["format"] = result["format"]
        response["duration"] = result.get("duration")
    elif "compression_ratio" in result:  # Video compression
        response["original_size"] = result.get("original_size")
        response["compression_ratio"] = result.get("compression_ratio")
        response["preset"] = result.get("preset")

    return response
