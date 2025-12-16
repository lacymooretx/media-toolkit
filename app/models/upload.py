"""
Upload session model for tracking chunked uploads.
"""

from datetime import datetime
from uuid import UUID as PyUUID

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class UploadStatus:
    """Upload status constants."""
    PENDING = "pending"
    UPLOADING = "uploading"
    COMPLETING = "completing"
    COMPLETED = "completed"
    FAILED = "failed"
    EXPIRED = "expired"


class UploadSession(Base):
    """Tracks chunked upload sessions."""

    __tablename__ = "upload_sessions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    session_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    user_id: Mapped[PyUUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    # File info
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    total_size: Mapped[int] = mapped_column(BigInteger, nullable=False)  # Total file size in bytes
    total_chunks: Mapped[int] = mapped_column(Integer, nullable=False)

    # Storage info
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False)  # S3 key
    s3_upload_id: Mapped[str | None] = mapped_column(String(256), nullable=True)  # Multipart upload ID

    # Status tracking
    status: Mapped[str] = mapped_column(String(32), default=UploadStatus.PENDING, nullable=False)
    chunks_received: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    bytes_received: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)

    # Relationships
    user = relationship("User", back_populates="upload_sessions")
    chunks = relationship("UploadChunk", back_populates="upload_session", cascade="all, delete-orphan")


class UploadChunk(Base):
    """Tracks individual chunks of an upload."""

    __tablename__ = "upload_chunks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    upload_session_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("upload_sessions.id", ondelete="CASCADE"), nullable=False
    )

    chunk_number: Mapped[int] = mapped_column(Integer, nullable=False)
    size: Mapped[int] = mapped_column(Integer, nullable=False)
    md5_hash: Mapped[str] = mapped_column(String(64), nullable=False)  # Stores SHA256 base64 hash
    etag: Mapped[str | None] = mapped_column(String(64), nullable=True)  # S3 ETag

    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    upload_session = relationship("UploadSession", back_populates="chunks")


class StoredFile(Base):
    """Tracks completed file uploads."""

    __tablename__ = "stored_files"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[PyUUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), nullable=False)

    # File info
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(128), nullable=False)
    size: Mapped[int] = mapped_column(BigInteger, nullable=False)

    # Storage info
    storage_key: Mapped[str] = mapped_column(String(512), nullable=False, unique=True)
    etag: Mapped[str | None] = mapped_column(String(64), nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

    # Relationships
    user = relationship("User", back_populates="stored_files")
