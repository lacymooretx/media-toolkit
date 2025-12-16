"""
Analytics Celery tasks for usage aggregation and cleanup.
"""

from datetime import date, timedelta

from celery import current_task

from app.worker import celery_app


@celery_app.task(bind=True, name="analytics.aggregate_daily_usage")
def aggregate_daily_usage_task(
    self,
    target_date_str: str | None = None,
) -> dict:
    """
    Aggregate usage statistics for a given date.

    Called by Celery beat daily to compute daily summaries.

    Args:
        target_date_str: Date string (YYYY-MM-DD). Defaults to yesterday.

    Returns:
        Dict with aggregation results
    """
    import asyncio
    from app.services.usage_service import aggregate_daily_usage

    if target_date_str:
        target_date = date.fromisoformat(target_date_str)
    else:
        target_date = date.today() - timedelta(days=1)

    async def _aggregate():
        current_task.update_state(
            state="PROGRESS",
            meta={"stage": "aggregating", "date": target_date.isoformat()},
        )

        users_processed = await aggregate_daily_usage(target_date=target_date)

        return {
            "success": True,
            "date": target_date.isoformat(),
            "users_processed": users_processed,
        }

    return asyncio.get_event_loop().run_until_complete(_aggregate())


@celery_app.task(bind=True, name="analytics.cleanup_old_operations")
def cleanup_old_operations_task(
    self,
    days_to_keep: int = 90,
) -> dict:
    """
    Clean up old file operation records (keep daily summaries).

    Detailed operation records older than days_to_keep are deleted,
    but daily summaries are preserved for long-term analytics.

    Args:
        days_to_keep: Number of days of detailed records to keep

    Returns:
        Dict with cleanup results
    """
    import asyncio
    from sqlalchemy import delete, func

    from app.core.database import AsyncSessionLocal
    from app.models.usage import FileOperation, AIServiceUsage

    cutoff_date = date.today() - timedelta(days=days_to_keep)

    async def _cleanup():
        async with AsyncSessionLocal() as db:
            # Delete old file operations
            file_result = await db.execute(
                delete(FileOperation).where(
                    func.date(FileOperation.created_at) < cutoff_date
                )
            )
            file_count = file_result.rowcount

            # Delete old AI usage records
            ai_result = await db.execute(
                delete(AIServiceUsage).where(
                    func.date(AIServiceUsage.created_at) < cutoff_date
                )
            )
            ai_count = ai_result.rowcount

            await db.commit()

            return {
                "success": True,
                "cutoff_date": cutoff_date.isoformat(),
                "file_operations_deleted": file_count,
                "ai_usage_records_deleted": ai_count,
            }

    return asyncio.get_event_loop().run_until_complete(_cleanup())


@celery_app.task(bind=True, name="analytics.backfill_daily_summaries")
def backfill_daily_summaries_task(
    self,
    start_date_str: str,
    end_date_str: str | None = None,
) -> dict:
    """
    Backfill daily summaries for a date range.

    Useful if the beat task was missed or for initial setup.

    Args:
        start_date_str: Start date (YYYY-MM-DD)
        end_date_str: End date (YYYY-MM-DD, defaults to yesterday)

    Returns:
        Dict with backfill results
    """
    import asyncio
    from app.services.usage_service import aggregate_daily_usage

    start_date = date.fromisoformat(start_date_str)
    end_date = date.fromisoformat(end_date_str) if end_date_str else date.today() - timedelta(days=1)

    async def _backfill():
        results = []
        current = start_date
        total_days = (end_date - start_date).days + 1

        while current <= end_date:
            day_num = (current - start_date).days + 1
            current_task.update_state(
                state="PROGRESS",
                meta={
                    "stage": "backfilling",
                    "current_date": current.isoformat(),
                    "progress": int((day_num / total_days) * 100),
                },
            )

            users_processed = await aggregate_daily_usage(target_date=current)
            results.append({
                "date": current.isoformat(),
                "users_processed": users_processed,
            })
            current += timedelta(days=1)

        return {
            "success": True,
            "start_date": start_date.isoformat(),
            "end_date": end_date.isoformat(),
            "days_processed": len(results),
            "results": results,
        }

    return asyncio.get_event_loop().run_until_complete(_backfill())
