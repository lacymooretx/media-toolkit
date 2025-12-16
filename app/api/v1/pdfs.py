"""
PDF processing API endpoints.

Supports: merge, split, extract pages, metadata extraction.
"""

import secrets
from typing import Annotated
from uuid import UUID

from celery.result import AsyncResult
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.auth.schemas import UserInfo
from app.services.pdf_tasks import (
    merge_pdfs_task,
    split_pdf_task,
    extract_pages_task,
    get_pdf_metadata_task,
)
from app.services.storage import storage_service
from app.worker import celery_app

router = APIRouter(prefix="/pdfs", tags=["pdfs"])


# Request/Response Models
class MergePdfsRequest(BaseModel):
    """Request to merge multiple PDFs."""
    source_keys: list[str] = Field(
        ...,
        min_length=2,
        max_length=100,
        description="S3 keys of source PDFs in merge order",
    )


class SplitPdfRequest(BaseModel):
    """Request to split a PDF by page ranges."""
    source_key: str = Field(..., description="S3 key of source PDF")
    page_ranges: list[tuple[int, int]] = Field(
        ...,
        min_length=1,
        max_length=100,
        description="List of (start, end) page ranges (1-indexed, inclusive)",
    )


class ExtractPagesRequest(BaseModel):
    """Request to extract specific pages from a PDF."""
    source_key: str = Field(..., description="S3 key of source PDF")
    pages: list[int] = Field(
        ...,
        min_length=1,
        max_length=1000,
        description="List of page numbers to extract (1-indexed)",
    )


class MetadataRequest(BaseModel):
    """Request to get PDF metadata."""
    source_key: str = Field(..., description="S3 key of source PDF")


class PdfJobResponse(BaseModel):
    """Response for PDF job submission."""
    job_id: str
    status: str
    message: str


class PdfJobStatusResponse(BaseModel):
    """Response for job status check."""
    job_id: str
    status: str
    progress: int | None = None
    stage: str | None = None
    result: dict | None = None
    error: str | None = None


def generate_output_key(user_id: UUID, prefix: str, suffix: str = "") -> str:
    """Generate output key for PDF operations."""
    job_id = secrets.token_hex(8)
    return f"pdf/{user_id}/{job_id}/{prefix}{suffix}"


@router.post("/merge", response_model=PdfJobResponse)
async def merge_pdfs_endpoint(
    request: MergePdfsRequest,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Merge multiple PDFs into a single PDF.

    PDFs are merged in the order provided. The conversion runs asynchronously.
    Use the returned job_id to check status.
    """
    # Verify all source files exist
    for source_key in request.source_keys:
        file_exists = await storage_service.file_exists(source_key)
        if not file_exists:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Source file not found: {source_key}",
            )

    # Generate output key
    target_key = generate_output_key(current_user.id, "merged", ".pdf")

    # Submit task
    task = merge_pdfs_task.delay(
        source_keys=request.source_keys,
        target_key=target_key,
    )

    return PdfJobResponse(
        job_id=task.id,
        status="submitted",
        message=f"Merge job submitted for {len(request.source_keys)} PDFs. Output: {target_key}",
    )


@router.post("/split", response_model=PdfJobResponse)
async def split_pdf_endpoint(
    request: SplitPdfRequest,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Split a PDF into multiple PDFs by page ranges.

    Page numbers are 1-indexed and inclusive (e.g., [1, 5] extracts pages 1-5).
    The split runs asynchronously. Use the returned job_id to check status.
    """
    # Verify source file exists
    file_exists = await storage_service.file_exists(request.source_key)
    if not file_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source file not found: {request.source_key}",
        )

    # Validate page ranges
    for start, end in request.page_ranges:
        if start < 1 or end < start:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid page range: ({start}, {end}). Start must be >= 1 and end >= start.",
            )

    # Generate output key prefix
    target_key_prefix = generate_output_key(current_user.id, "split/")

    # Submit task
    task = split_pdf_task.delay(
        source_key=request.source_key,
        target_key_prefix=target_key_prefix,
        page_ranges=request.page_ranges,
    )

    return PdfJobResponse(
        job_id=task.id,
        status="submitted",
        message=f"Split job submitted for {len(request.page_ranges)} page ranges.",
    )


@router.post("/extract", response_model=PdfJobResponse)
async def extract_pages_endpoint(
    request: ExtractPagesRequest,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Extract specific pages from a PDF into a new PDF.

    Page numbers are 1-indexed. Duplicate page numbers will include the page multiple times.
    The extraction runs asynchronously. Use the returned job_id to check status.
    """
    # Verify source file exists
    file_exists = await storage_service.file_exists(request.source_key)
    if not file_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source file not found: {request.source_key}",
        )

    # Validate page numbers
    for page in request.pages:
        if page < 1:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid page number: {page}. Page numbers must be >= 1.",
            )

    # Generate output key
    target_key = generate_output_key(current_user.id, "extracted", ".pdf")

    # Submit task
    task = extract_pages_task.delay(
        source_key=request.source_key,
        target_key=target_key,
        pages=request.pages,
    )

    return PdfJobResponse(
        job_id=task.id,
        status="submitted",
        message=f"Extract job submitted for {len(request.pages)} pages. Output: {target_key}",
    )


@router.post("/metadata", response_model=PdfJobStatusResponse)
async def get_pdf_metadata_endpoint(
    request: MetadataRequest,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Get metadata from a PDF.

    Returns page count, title, author, and other metadata if available.
    This is a quick operation that returns results directly.
    """
    # Verify source file exists
    file_exists = await storage_service.file_exists(request.source_key)
    if not file_exists:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Source file not found: {request.source_key}",
        )

    # Submit task (metadata extraction is quick, but we use Celery for consistency)
    task = get_pdf_metadata_task.delay(
        source_key=request.source_key,
    )

    return PdfJobStatusResponse(
        job_id=task.id,
        status="submitted",
        stage="queued",
    )


@router.get("/jobs/{job_id}", response_model=PdfJobStatusResponse)
async def get_job_status(
    job_id: str,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Get the status of a PDF processing job.
    """
    task = AsyncResult(job_id, app=celery_app)

    if task.state == "PENDING":
        return PdfJobStatusResponse(
            job_id=job_id,
            status="pending",
            progress=0,
            stage="queued",
        )
    elif task.state == "PROGRESS":
        meta = task.info or {}
        return PdfJobStatusResponse(
            job_id=job_id,
            status="processing",
            progress=meta.get("progress", 0),
            stage=meta.get("stage"),
        )
    elif task.state == "SUCCESS":
        return PdfJobStatusResponse(
            job_id=job_id,
            status="completed",
            progress=100,
            stage="complete",
            result=task.result,
        )
    elif task.state == "FAILURE":
        return PdfJobStatusResponse(
            job_id=job_id,
            status="failed",
            error=str(task.info) if task.info else "Unknown error",
        )
    else:
        return PdfJobStatusResponse(
            job_id=job_id,
            status=task.state.lower(),
        )


@router.get("/jobs/{job_id}/download")
async def get_output_download_url(
    job_id: str,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Get download URL for a completed PDF job.

    For merge and extract jobs, returns a single download URL.
    For split jobs, returns multiple download URLs (one per output file).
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
                "pages": output["pages"],
                "page_count": output["page_count"],
                "size": output["size"],
            })
        return {
            "downloads": downloads,
            "expires_in": 3600,
        }

    # Handle single output jobs (merge, extract)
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

    return {
        "download_url": url,
        "expires_in": 3600,
        "target_key": target_key,
        "output_size": result.get("output_size"),
        "page_count": result.get("total_pages") or result.get("extracted_pages"),
    }
