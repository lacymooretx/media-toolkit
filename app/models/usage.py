"""
Usage tracking models for analytics and cost monitoring.

Tracks:
- File operations (uploads, conversions, PDF ops, video ops)
- AI service usage (Gemini API calls and costs)
- Daily aggregated summaries
"""

from datetime import datetime, date
from decimal import Decimal
from uuid import UUID as PyUUID

from sqlalchemy import (
    BigInteger, Date, DateTime, ForeignKey, Integer, Numeric, String, Text, UniqueConstraint, func
)
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class OperationType:
    """Operation type constants."""
    # Upload operations
    UPLOAD = "upload"
    DOWNLOAD = "download"
    DELETE = "delete"

    # Image operations
    IMAGE_CONVERT = "image_convert"
    IMAGE_BATCH_CONVERT = "image_batch_convert"

    # PDF operations
    PDF_MERGE = "pdf_merge"
    PDF_SPLIT = "pdf_split"
    PDF_EXTRACT = "pdf_extract"
    PDF_METADATA = "pdf_metadata"

    # Video/Audio operations
    VIDEO_EXTRACT_AUDIO = "video_extract_audio"
    VIDEO_SPLIT = "video_split"
    VIDEO_COMPRESS = "video_compress"
    VIDEO_INFO = "video_info"

    # AI operations (tracked separately in ai_service_usage)
    AI_GENERATE = "ai_generate"
    AI_EDIT = "ai_edit"
    AI_REMOVE_BG = "ai_remove_background"
    AI_DESCRIBE = "ai_describe"


class FileOperation(Base):
    """
    Tracks all file operations performed by users.

    Used for:
    - User activity reporting
    - Storage usage tracking
    - Operation frequency analytics
    """

    __tablename__ = "file_operations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[PyUUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )

    # Operation details
    operation_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), default="completed", nullable=False)

    # File details
    input_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    input_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # bytes
    input_format: Mapped[str | None] = mapped_column(String(32), nullable=True)

    output_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    output_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)  # bytes
    output_format: Mapped[str | None] = mapped_column(String(32), nullable=True)

    # For batch operations (e.g., merge multiple PDFs)
    file_count: Mapped[int] = mapped_column(Integer, default=1, nullable=False)

    # Processing metrics
    processing_time_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Storage keys for audit
    input_storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    output_storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # Additional data (e.g., conversion settings, compression params)
    extra_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Error info if failed
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    # Relationships
    user = relationship("User", backref="file_operations")


class AIServiceUsage(Base):
    """
    Tracks AI service API calls and costs.

    Separate from file_operations because:
    - Has cost tracking
    - Different billing model (API calls, tokens)
    - Need detailed prompt/response tracking
    """

    __tablename__ = "ai_service_usage"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[PyUUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )

    # Service details
    service: Mapped[str] = mapped_column(String(32), default="gemini", nullable=False)  # gemini, openai, etc.
    model: Mapped[str] = mapped_column(String(64), nullable=False)  # gemini-2.0-flash-exp
    operation_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)  # generate, edit, etc.

    # Request details
    prompt: Mapped[str | None] = mapped_column(Text, nullable=True)  # Truncated for storage
    prompt_length: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Response details
    success: Mapped[bool] = mapped_column(default=True, nullable=False)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Token usage (if available from API)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Cost tracking (in USD, 8 decimal places for micropayments)
    estimated_cost: Mapped[Decimal | None] = mapped_column(Numeric(12, 8), nullable=True)

    # Output details (for image operations)
    output_width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_size: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    # Processing time
    processing_time_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Storage reference
    output_storage_key: Mapped[str | None] = mapped_column(String(512), nullable=True)

    # Additional data
    extra_data: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    # Relationships
    user = relationship("User", backref="ai_usage")


class DailyUsageSummary(Base):
    """
    Aggregated daily usage statistics per user.

    Pre-computed for fast dashboard queries.
    Updated by Celery beat task daily.
    """

    __tablename__ = "daily_usage_summary"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[PyUUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    date: Mapped[date] = mapped_column(Date, nullable=False, index=True)

    # File operations counts
    total_operations: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    upload_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    download_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    image_convert_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    pdf_operation_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    video_operation_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # AI operations counts
    ai_generate_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ai_edit_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    ai_other_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    # Storage metrics (bytes)
    bytes_uploaded: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    bytes_downloaded: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)
    bytes_processed: Mapped[int] = mapped_column(BigInteger, default=0, nullable=False)

    # Cost metrics (USD)
    ai_cost: Mapped[Decimal] = mapped_column(Numeric(12, 8), default=0, nullable=False)

    # Performance metrics
    avg_processing_time_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Timestamps
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    user = relationship("User", backref="daily_summaries")

    # Unique constraint: one row per user per day
    __table_args__ = (
        UniqueConstraint("user_id", "date", name="uq_daily_usage_user_date"),
    )
