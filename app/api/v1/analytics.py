"""
Analytics API endpoints for usage tracking and cost reporting.
"""

from datetime import date, timedelta
from decimal import Decimal
from typing import Annotated
from uuid import UUID
import csv
import io
import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select, func, and_
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.schemas import UserInfo
from app.core.database import get_db
from app.models.usage import FileOperation, AIServiceUsage, DailyUsageSummary, OperationType
from app.models.user import User

router = APIRouter(prefix="/analytics", tags=["analytics"])


# Response Models
class OperationCount(BaseModel):
    """Count of operations by type."""
    operation_type: str
    count: int
    total_bytes: int | None = None


class AIUsageSummary(BaseModel):
    """Summary of AI service usage."""
    operation_type: str
    count: int
    total_cost_usd: float
    total_tokens: int | None = None


class UserUsageResponse(BaseModel):
    """User's usage statistics."""
    user_id: str
    period_start: date
    period_end: date
    file_operations: list[OperationCount]
    ai_operations: list[AIUsageSummary]
    totals: dict


class DomainCostSummary(BaseModel):
    """Cost summary by domain."""
    domain: str
    user_count: int
    total_ai_operations: int
    total_ai_cost_usd: float
    total_file_operations: int


class DomainCostsResponse(BaseModel):
    """All domain cost summaries."""
    period_start: date
    period_end: date
    domains: list[DomainCostSummary]
    grand_totals: dict


class DailyUsagePoint(BaseModel):
    """Single day's usage data."""
    date: date
    operations: int
    ai_cost_usd: float
    bytes_processed: int


class UsageTrendResponse(BaseModel):
    """Usage trend over time."""
    period_start: date
    period_end: date
    data_points: list[DailyUsagePoint]


@router.get("/usage/me", response_model=UserUsageResponse)
async def get_my_usage(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    start_date: date | None = Query(None, description="Start date (defaults to 30 days ago)"),
    end_date: date | None = Query(None, description="End date (defaults to today)"),
    db: AsyncSession = Depends(get_db),
):
    """
    Get your own usage statistics.

    Returns file operations and AI usage for the specified period.
    """
    if end_date is None:
        end_date = date.today()
    if start_date is None:
        start_date = end_date - timedelta(days=30)

    # Get file operations
    file_ops_result = await db.execute(
        select(
            FileOperation.operation_type,
            func.count(FileOperation.id).label("count"),
            func.sum(FileOperation.input_size).label("input_bytes"),
            func.sum(FileOperation.output_size).label("output_bytes"),
        ).where(
            FileOperation.user_id == current_user.id,
            func.date(FileOperation.created_at) >= start_date,
            func.date(FileOperation.created_at) <= end_date,
        ).group_by(FileOperation.operation_type)
    )

    file_ops = [
        OperationCount(
            operation_type=row.operation_type,
            count=row.count,
            total_bytes=(row.input_bytes or 0) + (row.output_bytes or 0),
        )
        for row in file_ops_result
    ]

    # Get AI usage
    ai_result = await db.execute(
        select(
            AIServiceUsage.operation_type,
            func.count(AIServiceUsage.id).label("count"),
            func.sum(AIServiceUsage.estimated_cost).label("total_cost"),
            func.sum(AIServiceUsage.total_tokens).label("total_tokens"),
        ).where(
            AIServiceUsage.user_id == current_user.id,
            func.date(AIServiceUsage.created_at) >= start_date,
            func.date(AIServiceUsage.created_at) <= end_date,
        ).group_by(AIServiceUsage.operation_type)
    )

    ai_ops = [
        AIUsageSummary(
            operation_type=row.operation_type,
            count=row.count,
            total_cost_usd=float(row.total_cost or 0),
            total_tokens=row.total_tokens,
        )
        for row in ai_result
    ]

    # Calculate totals
    total_file_ops = sum(op.count for op in file_ops)
    total_ai_ops = sum(op.count for op in ai_ops)
    total_ai_cost = sum(op.total_cost_usd for op in ai_ops)
    total_bytes = sum(op.total_bytes or 0 for op in file_ops)

    return UserUsageResponse(
        user_id=str(current_user.id),
        period_start=start_date,
        period_end=end_date,
        file_operations=file_ops,
        ai_operations=ai_ops,
        totals={
            "total_file_operations": total_file_ops,
            "total_ai_operations": total_ai_ops,
            "total_ai_cost_usd": round(total_ai_cost, 4),
            "total_bytes_processed": total_bytes,
        },
    )


@router.get("/usage/user/{user_id}", response_model=UserUsageResponse)
async def get_user_usage(
    user_id: UUID,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Get usage statistics for a specific user (admin only - same domain).

    Users can only view usage for other users in their same domain.
    """
    # Check if target user exists and is in same domain
    target_user = await db.execute(
        select(User).where(User.id == user_id)
    )
    target = target_user.scalar_one_or_none()

    if not target:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found",
        )

    # Only allow viewing users in same domain
    if target.domain != current_user.domain:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="You can only view usage for users in your domain",
        )

    if end_date is None:
        end_date = date.today()
    if start_date is None:
        start_date = end_date - timedelta(days=30)

    # Same queries as /usage/me but for target user
    file_ops_result = await db.execute(
        select(
            FileOperation.operation_type,
            func.count(FileOperation.id).label("count"),
            func.sum(FileOperation.input_size).label("input_bytes"),
            func.sum(FileOperation.output_size).label("output_bytes"),
        ).where(
            FileOperation.user_id == user_id,
            func.date(FileOperation.created_at) >= start_date,
            func.date(FileOperation.created_at) <= end_date,
        ).group_by(FileOperation.operation_type)
    )

    file_ops = [
        OperationCount(
            operation_type=row.operation_type,
            count=row.count,
            total_bytes=(row.input_bytes or 0) + (row.output_bytes or 0),
        )
        for row in file_ops_result
    ]

    ai_result = await db.execute(
        select(
            AIServiceUsage.operation_type,
            func.count(AIServiceUsage.id).label("count"),
            func.sum(AIServiceUsage.estimated_cost).label("total_cost"),
            func.sum(AIServiceUsage.total_tokens).label("total_tokens"),
        ).where(
            AIServiceUsage.user_id == user_id,
            func.date(AIServiceUsage.created_at) >= start_date,
            func.date(AIServiceUsage.created_at) <= end_date,
        ).group_by(AIServiceUsage.operation_type)
    )

    ai_ops = [
        AIUsageSummary(
            operation_type=row.operation_type,
            count=row.count,
            total_cost_usd=float(row.total_cost or 0),
            total_tokens=row.total_tokens,
        )
        for row in ai_result
    ]

    total_file_ops = sum(op.count for op in file_ops)
    total_ai_ops = sum(op.count for op in ai_ops)
    total_ai_cost = sum(op.total_cost_usd for op in ai_ops)
    total_bytes = sum(op.total_bytes or 0 for op in file_ops)

    return UserUsageResponse(
        user_id=str(user_id),
        period_start=start_date,
        period_end=end_date,
        file_operations=file_ops,
        ai_operations=ai_ops,
        totals={
            "total_file_operations": total_file_ops,
            "total_ai_operations": total_ai_ops,
            "total_ai_cost_usd": round(total_ai_cost, 4),
            "total_bytes_processed": total_bytes,
        },
    )


@router.get("/costs/domain", response_model=DomainCostsResponse)
async def get_domain_costs(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Get cost breakdown by domain (admin view - shows your domain only).

    Useful for department/company cost tracking.
    """
    if end_date is None:
        end_date = date.today()
    if start_date is None:
        start_date = end_date - timedelta(days=30)

    # Get AI costs grouped by user's domain
    ai_costs_result = await db.execute(
        select(
            User.domain,
            func.count(func.distinct(User.id)).label("user_count"),
            func.count(AIServiceUsage.id).label("ai_op_count"),
            func.sum(AIServiceUsage.estimated_cost).label("ai_cost"),
        ).select_from(AIServiceUsage).join(
            User, AIServiceUsage.user_id == User.id
        ).where(
            User.domain == current_user.domain,  # Only show user's own domain
            func.date(AIServiceUsage.created_at) >= start_date,
            func.date(AIServiceUsage.created_at) <= end_date,
        ).group_by(User.domain)
    )

    # Get file operations count
    file_ops_result = await db.execute(
        select(
            User.domain,
            func.count(FileOperation.id).label("file_op_count"),
        ).select_from(FileOperation).join(
            User, FileOperation.user_id == User.id
        ).where(
            User.domain == current_user.domain,
            func.date(FileOperation.created_at) >= start_date,
            func.date(FileOperation.created_at) <= end_date,
        ).group_by(User.domain)
    )

    # Combine results
    ai_data = {row.domain: row for row in ai_costs_result}
    file_data = {row.domain: row for row in file_ops_result}

    domains = []
    for domain in set(list(ai_data.keys()) + list(file_data.keys())):
        ai = ai_data.get(domain)
        files = file_data.get(domain)

        domains.append(DomainCostSummary(
            domain=domain,
            user_count=ai.user_count if ai else 0,
            total_ai_operations=ai.ai_op_count if ai else 0,
            total_ai_cost_usd=float(ai.ai_cost or 0) if ai else 0,
            total_file_operations=files.file_op_count if files else 0,
        ))

    # Grand totals
    total_ai_cost = sum(d.total_ai_cost_usd for d in domains)
    total_ai_ops = sum(d.total_ai_operations for d in domains)
    total_file_ops = sum(d.total_file_operations for d in domains)
    total_users = sum(d.user_count for d in domains)

    return DomainCostsResponse(
        period_start=start_date,
        period_end=end_date,
        domains=domains,
        grand_totals={
            "total_users": total_users,
            "total_ai_operations": total_ai_ops,
            "total_ai_cost_usd": round(total_ai_cost, 4),
            "total_file_operations": total_file_ops,
        },
    )


@router.get("/trends/me", response_model=UsageTrendResponse)
async def get_my_usage_trend(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Get daily usage trend for current user.

    Returns daily data points for charts and visualizations.
    """
    if end_date is None:
        end_date = date.today()
    if start_date is None:
        start_date = end_date - timedelta(days=30)

    # Get daily summaries
    result = await db.execute(
        select(DailyUsageSummary).where(
            DailyUsageSummary.user_id == current_user.id,
            DailyUsageSummary.date >= start_date,
            DailyUsageSummary.date <= end_date,
        ).order_by(DailyUsageSummary.date)
    )

    summaries = {s.date: s for s in result.scalars()}

    # Fill in missing days with zeros
    data_points = []
    current = start_date
    while current <= end_date:
        summary = summaries.get(current)
        if summary:
            data_points.append(DailyUsagePoint(
                date=current,
                operations=summary.total_operations,
                ai_cost_usd=float(summary.ai_cost),
                bytes_processed=summary.bytes_processed,
            ))
        else:
            data_points.append(DailyUsagePoint(
                date=current,
                operations=0,
                ai_cost_usd=0.0,
                bytes_processed=0,
            ))
        current += timedelta(days=1)

    return UsageTrendResponse(
        period_start=start_date,
        period_end=end_date,
        data_points=data_points,
    )


@router.get("/export/me")
async def export_my_usage(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    format: str = Query("csv", description="Export format: csv or json"),
    start_date: date | None = Query(None),
    end_date: date | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Export your usage data as CSV or JSON.

    Useful for importing into spreadsheets or other tools.
    """
    if format not in ("csv", "json"):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Format must be 'csv' or 'json'",
        )

    if end_date is None:
        end_date = date.today()
    if start_date is None:
        start_date = end_date - timedelta(days=30)

    # Get all AI usage records
    ai_result = await db.execute(
        select(AIServiceUsage).where(
            AIServiceUsage.user_id == current_user.id,
            func.date(AIServiceUsage.created_at) >= start_date,
            func.date(AIServiceUsage.created_at) <= end_date,
        ).order_by(AIServiceUsage.created_at.desc())
    )
    ai_records = ai_result.scalars().all()

    # Get all file operations
    file_result = await db.execute(
        select(FileOperation).where(
            FileOperation.user_id == current_user.id,
            func.date(FileOperation.created_at) >= start_date,
            func.date(FileOperation.created_at) <= end_date,
        ).order_by(FileOperation.created_at.desc())
    )
    file_records = file_result.scalars().all()

    if format == "json":
        data = {
            "export_date": date.today().isoformat(),
            "period": {
                "start": start_date.isoformat(),
                "end": end_date.isoformat(),
            },
            "ai_operations": [
                {
                    "date": r.created_at.isoformat(),
                    "operation_type": r.operation_type,
                    "model": r.model,
                    "success": r.success,
                    "cost_usd": float(r.estimated_cost or 0),
                    "tokens": r.total_tokens,
                }
                for r in ai_records
            ],
            "file_operations": [
                {
                    "date": r.created_at.isoformat(),
                    "operation_type": r.operation_type,
                    "status": r.status,
                    "input_size": r.input_size,
                    "output_size": r.output_size,
                    "processing_time_ms": r.processing_time_ms,
                }
                for r in file_records
            ],
        }
        return data

    # CSV format
    output = io.StringIO()
    writer = csv.writer(output)

    # Write AI operations
    writer.writerow(["AI Operations"])
    writer.writerow(["Date", "Operation Type", "Model", "Success", "Cost (USD)", "Tokens"])
    for r in ai_records:
        writer.writerow([
            r.created_at.isoformat(),
            r.operation_type,
            r.model,
            r.success,
            float(r.estimated_cost or 0),
            r.total_tokens,
        ])

    writer.writerow([])  # Blank line

    # Write file operations
    writer.writerow(["File Operations"])
    writer.writerow(["Date", "Operation Type", "Status", "Input Size", "Output Size", "Processing Time (ms)"])
    for r in file_records:
        writer.writerow([
            r.created_at.isoformat(),
            r.operation_type,
            r.status,
            r.input_size,
            r.output_size,
            r.processing_time_ms,
        ])

    output.seek(0)
    filename = f"usage_export_{start_date}_{end_date}.csv"

    return StreamingResponse(
        iter([output.getvalue()]),
        media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )
