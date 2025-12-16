"""
Audit logging service for tracking all operations.

Provides async functions for logging audit events from
API endpoints, background tasks, and middleware.
"""

from datetime import datetime
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import AsyncSessionLocal
from app.core.security import hash_for_audit, mask_email, mask_ip
from app.models.audit import AuditLog, AuditEventType


async def log_audit_event(
    event_type: str,
    user_id: UUID | None = None,
    user_email: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    request_id: str | None = None,
    resource_type: str | None = None,
    resource_id: str | None = None,
    action: str | None = None,
    status: str = "success",
    error_message: str | None = None,
    details: dict | None = None,
    db: AsyncSession | None = None,
) -> AuditLog:
    """
    Log an audit event to the database.

    Args:
        event_type: Type of event (from AuditEventType constants)
        user_id: ID of user who performed the action
        user_email: Email of user (will be masked)
        ip_address: Client IP address (will be partially masked)
        user_agent: Client user agent string
        request_id: Unique request ID for correlation
        resource_type: Type of resource affected (e.g., "file", "user")
        resource_id: ID of resource affected
        action: Action performed (e.g., "create", "delete")
        status: Event status ("success", "failure", "error")
        error_message: Error details if failed
        details: Additional event-specific details
        db: Optional database session

    Returns:
        The created AuditLog record
    """
    should_close = db is None
    if db is None:
        db = AsyncSessionLocal()

    try:
        # Mask sensitive data
        masked_email = mask_email(user_email) if user_email else None
        masked_ip = mask_ip(ip_address) if ip_address else None
        ip_hash = hash_for_audit(ip_address) if ip_address else None

        audit_log = AuditLog(
            event_type=event_type,
            user_id=user_id,
            user_email=masked_email,
            ip_address=masked_ip,
            ip_hash=ip_hash,
            user_agent=user_agent[:512] if user_agent else None,
            request_id=request_id,
            resource_type=resource_type,
            resource_id=resource_id,
            action=action,
            status=status,
            error_message=error_message,
            details=details,
        )

        db.add(audit_log)
        await db.commit()
        await db.refresh(audit_log)
        return audit_log
    finally:
        if should_close:
            await db.close()


async def log_auth_event(
    event_type: str,
    user_id: UUID | None = None,
    user_email: str | None = None,
    ip_address: str | None = None,
    user_agent: str | None = None,
    success: bool = True,
    error_message: str | None = None,
    details: dict | None = None,
    db: AsyncSession | None = None,
) -> AuditLog:
    """
    Log an authentication event.

    Convenience function for auth-related logging.
    """
    return await log_audit_event(
        event_type=event_type,
        user_id=user_id,
        user_email=user_email,
        ip_address=ip_address,
        user_agent=user_agent,
        resource_type="session",
        action="authenticate",
        status="success" if success else "failure",
        error_message=error_message,
        details=details,
        db=db,
    )


async def log_file_operation(
    event_type: str,
    user_id: UUID,
    user_email: str | None,
    file_key: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
    file_size: int | None = None,
    file_type: str | None = None,
    success: bool = True,
    error_message: str | None = None,
    db: AsyncSession | None = None,
) -> AuditLog:
    """
    Log a file operation event.

    Convenience function for file-related logging.
    """
    details = {}
    if file_size:
        details["file_size"] = file_size
    if file_type:
        details["file_type"] = file_type

    return await log_audit_event(
        event_type=event_type,
        user_id=user_id,
        user_email=user_email,
        ip_address=ip_address,
        user_agent=user_agent,
        resource_type="file",
        resource_id=file_key,
        action=event_type.split(".")[-1],  # e.g., "upload" from "file.upload"
        status="success" if success else "failure",
        error_message=error_message,
        details=details if details else None,
        db=db,
    )


async def log_gdpr_event(
    event_type: str,
    user_id: UUID,
    user_email: str | None,
    request_type: str,
    ip_address: str | None = None,
    user_agent: str | None = None,
    details: dict | None = None,
    db: AsyncSession | None = None,
) -> AuditLog:
    """
    Log a GDPR-related event.

    Convenience function for GDPR compliance logging.
    """
    return await log_audit_event(
        event_type=event_type,
        user_id=user_id,
        user_email=user_email,
        ip_address=ip_address,
        user_agent=user_agent,
        resource_type="gdpr_request",
        resource_id=str(user_id),
        action=request_type,
        status="success",
        details=details,
        db=db,
    )


async def get_user_audit_logs(
    user_id: UUID,
    limit: int = 100,
    offset: int = 0,
    event_type: str | None = None,
    db: AsyncSession | None = None,
) -> list[AuditLog]:
    """
    Get audit logs for a specific user.

    Args:
        user_id: User ID to get logs for
        limit: Maximum number of logs to return
        offset: Number of logs to skip
        event_type: Optional filter by event type

    Returns:
        List of AuditLog records
    """
    from sqlalchemy import select

    should_close = db is None
    if db is None:
        db = AsyncSessionLocal()

    try:
        query = select(AuditLog).where(AuditLog.user_id == user_id)

        if event_type:
            query = query.where(AuditLog.event_type == event_type)

        query = query.order_by(AuditLog.event_time.desc()).offset(offset).limit(limit)

        result = await db.execute(query)
        return list(result.scalars().all())
    finally:
        if should_close:
            await db.close()
