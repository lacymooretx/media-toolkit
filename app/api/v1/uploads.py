"""
Upload API endpoints for chunked file uploads.

Supports files up to 10GB via multipart upload to MinIO.
"""

import secrets
from datetime import datetime, timedelta, timezone
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.auth.dependencies import get_current_user
from app.auth.schemas import UserInfo
from app.core.config import get_settings
from app.core.database import get_db
from app.models.upload import StoredFile, UploadChunk, UploadSession, UploadStatus
from app.services.storage import calculate_sha256_base64, storage_service

router = APIRouter(prefix="/uploads", tags=["uploads"])
settings = get_settings()


# Request/Response Models
class InitUploadRequest(BaseModel):
    """Request to initialize a chunked upload."""
    filename: str = Field(..., min_length=1, max_length=255)
    content_type: str = Field(default="application/octet-stream", max_length=128)
    total_size: int = Field(..., gt=0, le=settings.max_upload_size)


class InitUploadResponse(BaseModel):
    """Response with upload session details."""
    session_id: str
    chunk_size: int
    total_chunks: int
    expires_at: datetime


class ChunkUploadResponse(BaseModel):
    """Response after uploading a chunk."""
    chunk_number: int
    chunks_received: int
    total_chunks: int
    bytes_received: int
    total_size: int


class UploadStatusResponse(BaseModel):
    """Upload session status."""
    session_id: str
    filename: str
    status: str
    chunks_received: int
    total_chunks: int
    bytes_received: int
    total_size: int
    created_at: datetime
    expires_at: datetime


class CompleteUploadResponse(BaseModel):
    """Response after completing upload."""
    file_id: int
    key: str  # Storage key for use with processing endpoints
    filename: str
    size: int
    content_type: str
    download_url: str


class FileInfo(BaseModel):
    """File information."""
    id: int
    key: str  # Storage key for use with processing endpoints
    filename: str
    size: int
    content_type: str
    created_at: datetime


class FileListResponse(BaseModel):
    """List of user's files."""
    files: list[FileInfo]
    total: int


class DownloadUrlResponse(BaseModel):
    """Presigned download URL."""
    url: str
    expires_in: int


# Helper functions
def generate_session_id() -> str:
    """Generate a unique session ID."""
    return secrets.token_urlsafe(32)


def generate_storage_key(user_id: UUID, session_id: str, filename: str) -> str:
    """Generate a storage key for a file."""
    # Use user_id/session_id/filename pattern for organization
    safe_filename = "".join(c if c.isalnum() or c in ".-_" else "_" for c in filename)
    return f"uploads/{user_id}/{session_id}/{safe_filename}"


def calculate_total_chunks(total_size: int, chunk_size: int) -> int:
    """Calculate the number of chunks needed for a file."""
    return (total_size + chunk_size - 1) // chunk_size


# Endpoints
@router.post("/init", response_model=InitUploadResponse)
async def init_upload(
    request: InitUploadRequest,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """
    Initialize a chunked upload session.

    Returns session ID and chunk size for the client to use.
    """
    session_id = generate_session_id()
    total_chunks = calculate_total_chunks(request.total_size, settings.chunk_size)
    storage_key = generate_storage_key(current_user.id, session_id, request.filename)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=settings.upload_expiry_hours)

    # Start multipart upload in MinIO
    s3_upload_id = await storage_service.start_multipart_upload(
        key=storage_key,
        content_type=request.content_type,
    )

    # Create upload session in database
    upload_session = UploadSession(
        session_id=session_id,
        user_id=current_user.id,
        filename=request.filename,
        content_type=request.content_type,
        total_size=request.total_size,
        total_chunks=total_chunks,
        storage_key=storage_key,
        s3_upload_id=s3_upload_id,
        status=UploadStatus.UPLOADING,
        expires_at=expires_at,
    )
    db.add(upload_session)
    await db.commit()

    return InitUploadResponse(
        session_id=session_id,
        chunk_size=settings.chunk_size,
        total_chunks=total_chunks,
        expires_at=expires_at,
    )


@router.post("/{session_id}/chunks/{chunk_number}", response_model=ChunkUploadResponse)
async def upload_chunk(
    session_id: str,
    chunk_number: int,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    chunk: UploadFile = File(...),
    md5: str = Form(..., description="Base64-encoded SHA256 hash of the chunk data"),
):
    """
    Upload a single chunk.

    Chunk numbers start at 1. MD5 hash is required for verification.
    """
    # Get upload session
    result = await db.execute(
        select(UploadSession)
        .where(
            UploadSession.session_id == session_id,
            UploadSession.user_id == current_user.id,
        )
        .options(selectinload(UploadSession.chunks))
    )
    upload_session = result.scalar_one_or_none()

    if not upload_session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Upload session not found",
        )

    if upload_session.status != UploadStatus.UPLOADING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Upload session is not active (status: {upload_session.status})",
        )

    if datetime.now(timezone.utc) > upload_session.expires_at:
        upload_session.status = UploadStatus.EXPIRED
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Upload session has expired",
        )

    if chunk_number < 1 or chunk_number > upload_session.total_chunks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid chunk number. Must be between 1 and {upload_session.total_chunks}",
        )

    # Check if chunk already uploaded
    existing_chunk = next(
        (c for c in upload_session.chunks if c.chunk_number == chunk_number),
        None,
    )
    if existing_chunk:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Chunk {chunk_number} already uploaded",
        )

    # Read chunk data
    chunk_data = await chunk.read()
    chunk_size = len(chunk_data)

    # Verify SHA256 hash
    calculated_hash = calculate_sha256_base64(chunk_data)
    if calculated_hash != md5:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="SHA256 checksum mismatch",
        )

    # Upload to S3
    part_result = await storage_service.upload_part(
        key=upload_session.storage_key,
        upload_id=upload_session.s3_upload_id,
        part_number=chunk_number,
        data=chunk_data,
    )

    # Record chunk in database
    db_chunk = UploadChunk(
        upload_session_id=upload_session.id,
        chunk_number=chunk_number,
        size=chunk_size,
        md5_hash=calculated_hash,  # Now stores SHA256 hash
        etag=part_result["etag"],
    )
    db.add(db_chunk)

    # Update session progress
    upload_session.chunks_received += 1
    upload_session.bytes_received += chunk_size
    await db.commit()

    return ChunkUploadResponse(
        chunk_number=chunk_number,
        chunks_received=upload_session.chunks_received,
        total_chunks=upload_session.total_chunks,
        bytes_received=upload_session.bytes_received,
        total_size=upload_session.total_size,
    )


@router.post("/{session_id}/complete", response_model=CompleteUploadResponse)
async def complete_upload(
    session_id: str,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """
    Complete a chunked upload.

    Assembles all chunks into the final file.
    """
    # Get upload session with chunks
    result = await db.execute(
        select(UploadSession)
        .where(
            UploadSession.session_id == session_id,
            UploadSession.user_id == current_user.id,
        )
        .options(selectinload(UploadSession.chunks))
    )
    upload_session = result.scalar_one_or_none()

    if not upload_session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Upload session not found",
        )

    if upload_session.status != UploadStatus.UPLOADING:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Upload session cannot be completed (status: {upload_session.status})",
        )

    if upload_session.chunks_received != upload_session.total_chunks:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Not all chunks uploaded. Received {upload_session.chunks_received}/{upload_session.total_chunks}",
        )

    # Mark as completing
    upload_session.status = UploadStatus.COMPLETING
    await db.commit()

    try:
        # Complete multipart upload in S3
        parts = [
            {"part_number": c.chunk_number, "etag": c.etag}
            for c in upload_session.chunks
        ]
        complete_result = await storage_service.complete_multipart_upload(
            key=upload_session.storage_key,
            upload_id=upload_session.s3_upload_id,
            parts=parts,
        )

        # Create stored file record
        stored_file = StoredFile(
            user_id=current_user.id,
            filename=upload_session.filename,
            content_type=upload_session.content_type,
            size=upload_session.total_size,
            storage_key=upload_session.storage_key,
            etag=complete_result.get("etag"),
        )
        db.add(stored_file)

        # Mark upload as completed
        upload_session.status = UploadStatus.COMPLETED
        upload_session.completed_at = datetime.now(timezone.utc)
        await db.commit()
        await db.refresh(stored_file)

        # Generate download URL
        download_url = await storage_service.get_presigned_download_url(
            key=upload_session.storage_key,
            filename=upload_session.filename,
            expires_in=3600,
        )

        return CompleteUploadResponse(
            file_id=stored_file.id,
            key=stored_file.storage_key,
            filename=stored_file.filename,
            size=stored_file.size,
            content_type=stored_file.content_type,
            download_url=download_url,
        )

    except Exception as e:
        upload_session.status = UploadStatus.FAILED
        await db.commit()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to complete upload: {str(e)}",
        )


@router.get("/{session_id}/status", response_model=UploadStatusResponse)
async def get_upload_status(
    session_id: str,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Get the status of an upload session."""
    result = await db.execute(
        select(UploadSession).where(
            UploadSession.session_id == session_id,
            UploadSession.user_id == current_user.id,
        )
    )
    upload_session = result.scalar_one_or_none()

    if not upload_session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Upload session not found",
        )

    return UploadStatusResponse(
        session_id=upload_session.session_id,
        filename=upload_session.filename,
        status=upload_session.status,
        chunks_received=upload_session.chunks_received,
        total_chunks=upload_session.total_chunks,
        bytes_received=upload_session.bytes_received,
        total_size=upload_session.total_size,
        created_at=upload_session.created_at,
        expires_at=upload_session.expires_at,
    )


@router.delete("/{session_id}")
async def cancel_upload(
    session_id: str,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Cancel an upload session and clean up resources."""
    result = await db.execute(
        select(UploadSession).where(
            UploadSession.session_id == session_id,
            UploadSession.user_id == current_user.id,
        )
    )
    upload_session = result.scalar_one_or_none()

    if not upload_session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Upload session not found",
        )

    # Abort multipart upload if still in progress
    if upload_session.s3_upload_id and upload_session.status in [
        UploadStatus.PENDING,
        UploadStatus.UPLOADING,
    ]:
        try:
            await storage_service.abort_multipart_upload(
                key=upload_session.storage_key,
                upload_id=upload_session.s3_upload_id,
            )
        except Exception:
            pass  # Ignore errors during cleanup

    # Delete session from database (cascades to chunks)
    await db.delete(upload_session)
    await db.commit()

    return {"message": "Upload cancelled"}


# File management endpoints
@router.get("/files", response_model=FileListResponse)
async def list_files(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """List all files uploaded by the current user."""
    result = await db.execute(
        select(StoredFile)
        .where(StoredFile.user_id == current_user.id)
        .order_by(StoredFile.created_at.desc())
    )
    files = result.scalars().all()

    return FileListResponse(
        files=[
            FileInfo(
                id=f.id,
                key=f.storage_key,
                filename=f.filename,
                size=f.size,
                content_type=f.content_type,
                created_at=f.created_at,
            )
            for f in files
        ],
        total=len(files),
    )


@router.get("/files/{file_id}/download", response_model=DownloadUrlResponse)
async def get_download_url(
    file_id: int,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
    expires_in: int = 3600,
):
    """Get a presigned download URL for a file."""
    result = await db.execute(
        select(StoredFile).where(
            StoredFile.id == file_id,
            StoredFile.user_id == current_user.id,
        )
    )
    stored_file = result.scalar_one_or_none()

    if not stored_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found",
        )

    url = await storage_service.get_presigned_download_url(
        key=stored_file.storage_key,
        filename=stored_file.filename,
        expires_in=min(expires_in, 86400),  # Max 24 hours
    )

    return DownloadUrlResponse(url=url, expires_in=expires_in)


@router.delete("/files/{file_id}")
async def delete_file(
    file_id: int,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """Delete a file."""
    result = await db.execute(
        select(StoredFile).where(
            StoredFile.id == file_id,
            StoredFile.user_id == current_user.id,
        )
    )
    stored_file = result.scalar_one_or_none()

    if not stored_file:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="File not found",
        )

    # Delete from S3
    try:
        await storage_service.delete_file(stored_file.storage_key)
    except Exception:
        pass  # Continue even if S3 delete fails

    # Delete from database
    await db.delete(stored_file)
    await db.commit()

    return {"message": "File deleted"}
