"""
Usage tracking service for logging file operations and AI usage.

Provides async functions to log operations that can be called from
both API endpoints and Celery tasks.
"""

import time
from datetime import datetime, date
from decimal import Decimal
from uuid import UUID
from typing import Any

from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.dialects.postgresql import insert

from app.core.database import AsyncSessionLocal
from app.models.usage import (
    FileOperation, AIServiceUsage, DailyUsageSummary, OperationType
)


# Gemini API pricing (approximate, per 1M tokens)
# https://ai.google.dev/pricing
GEMINI_PRICING = {
    "gemini-2.0-flash-exp": {
        "input_per_1m": Decimal("0.075"),  # $0.075 per 1M input tokens
        "output_per_1m": Decimal("0.30"),  # $0.30 per 1M output tokens
        "image_per_1k": Decimal("0.0025"),  # Approximate per image generated
    },
    "default": {
        "input_per_1m": Decimal("0.10"),
        "output_per_1m": Decimal("0.40"),
        "image_per_1k": Decimal("0.005"),
    },
}


def estimate_gemini_cost(
    model: str,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    image_generated: bool = False,
) -> Decimal:
    """
    Estimate the cost of a Gemini API call.

    For image generation, we use a flat rate per image since
    token counts aren't always available.
    """
    pricing = GEMINI_PRICING.get(model, GEMINI_PRICING["default"])

    cost = Decimal("0")

    if input_tokens:
        cost += (Decimal(input_tokens) / Decimal("1000000")) * pricing["input_per_1m"]

    if output_tokens:
        cost += (Decimal(output_tokens) / Decimal("1000000")) * pricing["output_per_1m"]

    if image_generated:
        cost += pricing["image_per_1k"] / Decimal("1000")  # Per image

    return cost


async def log_file_operation(
    user_id: UUID,
    operation_type: str,
    input_filename: str | None = None,
    input_size: int | None = None,
    input_format: str | None = None,
    output_filename: str | None = None,
    output_size: int | None = None,
    output_format: str | None = None,
    file_count: int = 1,
    processing_time_ms: int | None = None,
    input_storage_key: str | None = None,
    output_storage_key: str | None = None,
    metadata: dict | None = None,
    status: str = "completed",
    error_message: str | None = None,
    db: AsyncSession | None = None,
) -> FileOperation:
    """
    Log a file operation to the database.

    Args:
        user_id: User who performed the operation
        operation_type: Type of operation (from OperationType constants)
        input_filename: Original filename
        input_size: Input file size in bytes
        input_format: Input file format (e.g., 'png', 'pdf')
        output_filename: Output filename
        output_size: Output file size in bytes
        output_format: Output file format
        file_count: Number of files processed (for batch operations)
        processing_time_ms: Processing time in milliseconds
        input_storage_key: S3 key of input file
        output_storage_key: S3 key of output file
        metadata: Additional operation metadata
        status: Operation status ('completed', 'failed', etc.)
        error_message: Error message if failed
        db: Optional database session (creates new one if not provided)

    Returns:
        The created FileOperation record
    """
    should_close = db is None
    if db is None:
        db = AsyncSessionLocal()

    try:
        operation = FileOperation(
            user_id=user_id,
            operation_type=operation_type,
            status=status,
            input_filename=input_filename,
            input_size=input_size,
            input_format=input_format,
            output_filename=output_filename,
            output_size=output_size,
            output_format=output_format,
            file_count=file_count,
            processing_time_ms=processing_time_ms,
            input_storage_key=input_storage_key,
            output_storage_key=output_storage_key,
            extra_data=metadata,
            error_message=error_message,
        )
        db.add(operation)
        await db.commit()
        await db.refresh(operation)
        return operation
    finally:
        if should_close:
            await db.close()


async def log_ai_usage(
    user_id: UUID,
    operation_type: str,
    model: str,
    prompt: str | None = None,
    success: bool = True,
    error_message: str | None = None,
    input_tokens: int | None = None,
    output_tokens: int | None = None,
    output_width: int | None = None,
    output_height: int | None = None,
    output_size: int | None = None,
    processing_time_ms: int | None = None,
    output_storage_key: str | None = None,
    metadata: dict | None = None,
    db: AsyncSession | None = None,
) -> AIServiceUsage:
    """
    Log an AI service API call to the database.

    Args:
        user_id: User who made the request
        operation_type: Type of operation (generate, edit, etc.)
        model: Model used (e.g., 'gemini-2.0-flash-exp')
        prompt: The prompt text (truncated to 1000 chars)
        success: Whether the operation succeeded
        error_message: Error message if failed
        input_tokens: Number of input tokens
        output_tokens: Number of output tokens
        output_width: Output image width
        output_height: Output image height
        output_size: Output file size in bytes
        processing_time_ms: Processing time in milliseconds
        output_storage_key: S3 key of output file
        metadata: Additional metadata
        db: Optional database session

    Returns:
        The created AIServiceUsage record
    """
    should_close = db is None
    if db is None:
        db = AsyncSessionLocal()

    try:
        # Truncate prompt for storage
        truncated_prompt = prompt[:1000] if prompt else None
        prompt_length = len(prompt) if prompt else None

        # Calculate total tokens
        total_tokens = None
        if input_tokens or output_tokens:
            total_tokens = (input_tokens or 0) + (output_tokens or 0)

        # Estimate cost
        estimated_cost = estimate_gemini_cost(
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            image_generated=operation_type in [
                OperationType.AI_GENERATE,
                OperationType.AI_EDIT,
                OperationType.AI_REMOVE_BG,
            ],
        )

        usage = AIServiceUsage(
            user_id=user_id,
            service="gemini",
            model=model,
            operation_type=operation_type,
            prompt=truncated_prompt,
            prompt_length=prompt_length,
            success=success,
            error_message=error_message,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            total_tokens=total_tokens,
            estimated_cost=estimated_cost,
            output_width=output_width,
            output_height=output_height,
            output_size=output_size,
            processing_time_ms=processing_time_ms,
            output_storage_key=output_storage_key,
            extra_data=metadata,
        )
        db.add(usage)
        await db.commit()
        await db.refresh(usage)
        return usage
    finally:
        if should_close:
            await db.close()


async def get_user_usage_summary(
    user_id: UUID,
    start_date: date | None = None,
    end_date: date | None = None,
    db: AsyncSession | None = None,
) -> dict[str, Any]:
    """
    Get usage summary for a user within a date range.

    Args:
        user_id: User ID
        start_date: Start date (defaults to 30 days ago)
        end_date: End date (defaults to today)
        db: Optional database session

    Returns:
        Dict with usage statistics
    """
    from datetime import timedelta

    should_close = db is None
    if db is None:
        db = AsyncSessionLocal()

    try:
        if end_date is None:
            end_date = date.today()
        if start_date is None:
            start_date = end_date - timedelta(days=30)

        # Get file operations
        file_ops_query = select(
            FileOperation.operation_type,
            func.count(FileOperation.id).label("count"),
            func.sum(FileOperation.input_size).label("input_bytes"),
            func.sum(FileOperation.output_size).label("output_bytes"),
        ).where(
            FileOperation.user_id == user_id,
            func.date(FileOperation.created_at) >= start_date,
            func.date(FileOperation.created_at) <= end_date,
        ).group_by(FileOperation.operation_type)

        file_ops_result = await db.execute(file_ops_query)
        file_ops = {
            row.operation_type: {
                "count": row.count,
                "input_bytes": row.input_bytes or 0,
                "output_bytes": row.output_bytes or 0,
            }
            for row in file_ops_result
        }

        # Get AI usage
        ai_usage_query = select(
            AIServiceUsage.operation_type,
            func.count(AIServiceUsage.id).label("count"),
            func.sum(AIServiceUsage.estimated_cost).label("total_cost"),
            func.sum(AIServiceUsage.total_tokens).label("total_tokens"),
        ).where(
            AIServiceUsage.user_id == user_id,
            func.date(AIServiceUsage.created_at) >= start_date,
            func.date(AIServiceUsage.created_at) <= end_date,
        ).group_by(AIServiceUsage.operation_type)

        ai_result = await db.execute(ai_usage_query)
        ai_ops = {
            row.operation_type: {
                "count": row.count,
                "total_cost": float(row.total_cost or 0),
                "total_tokens": row.total_tokens or 0,
            }
            for row in ai_result
        }

        # Total AI cost
        total_ai_cost = sum(op["total_cost"] for op in ai_ops.values())

        return {
            "user_id": str(user_id),
            "period": {
                "start": start_date.isoformat(),
                "end": end_date.isoformat(),
            },
            "file_operations": file_ops,
            "ai_operations": ai_ops,
            "totals": {
                "total_file_operations": sum(op["count"] for op in file_ops.values()),
                "total_ai_operations": sum(op["count"] for op in ai_ops.values()),
                "total_ai_cost_usd": total_ai_cost,
            },
        }
    finally:
        if should_close:
            await db.close()


async def aggregate_daily_usage(
    target_date: date | None = None,
    db: AsyncSession | None = None,
) -> int:
    """
    Aggregate usage statistics for a given date into daily summaries.

    Called by Celery beat task daily. Processes all users who had
    activity on the target date.

    Args:
        target_date: Date to aggregate (defaults to yesterday)
        db: Optional database session

    Returns:
        Number of users processed
    """
    from datetime import timedelta

    should_close = db is None
    if db is None:
        db = AsyncSessionLocal()

    try:
        if target_date is None:
            target_date = date.today() - timedelta(days=1)

        # Get all users with file operations on target date
        file_users_query = select(FileOperation.user_id).where(
            func.date(FileOperation.created_at) == target_date
        ).distinct()
        file_users_result = await db.execute(file_users_query)
        file_user_ids = {row[0] for row in file_users_result}

        # Get all users with AI usage on target date
        ai_users_query = select(AIServiceUsage.user_id).where(
            func.date(AIServiceUsage.created_at) == target_date
        ).distinct()
        ai_users_result = await db.execute(ai_users_query)
        ai_user_ids = {row[0] for row in ai_users_result}

        all_user_ids = file_user_ids | ai_user_ids

        for user_id in all_user_ids:
            # Aggregate file operations
            file_stats = await db.execute(
                select(
                    func.count(FileOperation.id).label("total"),
                    func.sum(FileOperation.input_size).label("bytes_in"),
                    func.sum(FileOperation.output_size).label("bytes_out"),
                    func.avg(FileOperation.processing_time_ms).label("avg_time"),
                ).where(
                    FileOperation.user_id == user_id,
                    func.date(FileOperation.created_at) == target_date,
                )
            )
            file_row = file_stats.first()

            # Count by operation type
            op_counts_result = await db.execute(
                select(
                    FileOperation.operation_type,
                    func.count(FileOperation.id).label("count"),
                ).where(
                    FileOperation.user_id == user_id,
                    func.date(FileOperation.created_at) == target_date,
                ).group_by(FileOperation.operation_type)
            )
            op_counts = {row.operation_type: row.count for row in op_counts_result}

            # Aggregate AI usage
            ai_stats = await db.execute(
                select(
                    func.count(AIServiceUsage.id).label("total"),
                    func.sum(AIServiceUsage.estimated_cost).label("cost"),
                ).where(
                    AIServiceUsage.user_id == user_id,
                    func.date(AIServiceUsage.created_at) == target_date,
                )
            )
            ai_row = ai_stats.first()

            # AI operation counts
            ai_op_counts_result = await db.execute(
                select(
                    AIServiceUsage.operation_type,
                    func.count(AIServiceUsage.id).label("count"),
                ).where(
                    AIServiceUsage.user_id == user_id,
                    func.date(AIServiceUsage.created_at) == target_date,
                ).group_by(AIServiceUsage.operation_type)
            )
            ai_op_counts = {row.operation_type: row.count for row in ai_op_counts_result}

            # Upsert daily summary
            stmt = insert(DailyUsageSummary).values(
                user_id=user_id,
                date=target_date,
                total_operations=file_row.total or 0,
                upload_count=op_counts.get(OperationType.UPLOAD, 0),
                download_count=op_counts.get(OperationType.DOWNLOAD, 0),
                image_convert_count=op_counts.get(OperationType.IMAGE_CONVERT, 0) + op_counts.get(OperationType.IMAGE_BATCH_CONVERT, 0),
                pdf_operation_count=sum(op_counts.get(k, 0) for k in [
                    OperationType.PDF_MERGE, OperationType.PDF_SPLIT,
                    OperationType.PDF_EXTRACT, OperationType.PDF_METADATA,
                ]),
                video_operation_count=sum(op_counts.get(k, 0) for k in [
                    OperationType.VIDEO_EXTRACT_AUDIO, OperationType.VIDEO_SPLIT,
                    OperationType.VIDEO_COMPRESS, OperationType.VIDEO_INFO,
                ]),
                ai_generate_count=ai_op_counts.get(OperationType.AI_GENERATE, 0),
                ai_edit_count=ai_op_counts.get(OperationType.AI_EDIT, 0),
                ai_other_count=ai_op_counts.get(OperationType.AI_REMOVE_BG, 0) + ai_op_counts.get(OperationType.AI_DESCRIBE, 0),
                bytes_uploaded=file_row.bytes_in or 0,
                bytes_downloaded=file_row.bytes_out or 0,
                bytes_processed=(file_row.bytes_in or 0) + (file_row.bytes_out or 0),
                ai_cost=ai_row.cost or Decimal("0"),
                avg_processing_time_ms=int(file_row.avg_time) if file_row.avg_time else None,
            ).on_conflict_do_update(
                constraint="uq_daily_usage_user_date",
                set_={
                    "total_operations": file_row.total or 0,
                    "upload_count": op_counts.get(OperationType.UPLOAD, 0),
                    "download_count": op_counts.get(OperationType.DOWNLOAD, 0),
                    "image_convert_count": op_counts.get(OperationType.IMAGE_CONVERT, 0) + op_counts.get(OperationType.IMAGE_BATCH_CONVERT, 0),
                    "pdf_operation_count": sum(op_counts.get(k, 0) for k in [
                        OperationType.PDF_MERGE, OperationType.PDF_SPLIT,
                        OperationType.PDF_EXTRACT, OperationType.PDF_METADATA,
                    ]),
                    "video_operation_count": sum(op_counts.get(k, 0) for k in [
                        OperationType.VIDEO_EXTRACT_AUDIO, OperationType.VIDEO_SPLIT,
                        OperationType.VIDEO_COMPRESS, OperationType.VIDEO_INFO,
                    ]),
                    "ai_generate_count": ai_op_counts.get(OperationType.AI_GENERATE, 0),
                    "ai_edit_count": ai_op_counts.get(OperationType.AI_EDIT, 0),
                    "ai_other_count": ai_op_counts.get(OperationType.AI_REMOVE_BG, 0) + ai_op_counts.get(OperationType.AI_DESCRIBE, 0),
                    "bytes_uploaded": file_row.bytes_in or 0,
                    "bytes_downloaded": file_row.bytes_out or 0,
                    "bytes_processed": (file_row.bytes_in or 0) + (file_row.bytes_out or 0),
                    "ai_cost": ai_row.cost or Decimal("0"),
                    "avg_processing_time_ms": int(file_row.avg_time) if file_row.avg_time else None,
                    "updated_at": func.now(),
                }
            )
            await db.execute(stmt)

        await db.commit()
        return len(all_user_ids)
    finally:
        if should_close:
            await db.close()


class UsageTimer:
    """Context manager for timing operations."""

    def __init__(self):
        self.start_time: float | None = None
        self.end_time: float | None = None

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.end_time = time.time()
        return False

    @property
    def elapsed_ms(self) -> int:
        """Get elapsed time in milliseconds."""
        if self.start_time is None or self.end_time is None:
            return 0
        return int((self.end_time - self.start_time) * 1000)
