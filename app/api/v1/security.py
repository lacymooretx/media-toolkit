"""
Security and GDPR compliance API endpoints.

Provides:
- GDPR data export (right to data portability)
- GDPR deletion request (right to be forgotten)
- User audit log access
"""

import json
import secrets
from datetime import datetime, timedelta
from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
from sqlalchemy import select, delete, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user
from app.auth.schemas import UserInfo
from app.core.database import get_db
from app.models.audit import AuditLog, GDPRRequest, AuditEventType
from app.models.usage import FileOperation, AIServiceUsage, DailyUsageSummary
from app.models.upload import UploadSession, StoredFile
from app.models.user import User
from app.services.audit_service import log_gdpr_event, get_user_audit_logs
from app.services.storage import storage_service

router = APIRouter(prefix="/security", tags=["security"])


# Response Models
class GDPRExportResponse(BaseModel):
    """Response for GDPR export request."""
    request_id: int
    status: str
    message: str
    download_url: str | None = None
    expires_at: datetime | None = None


class GDPRDeleteResponse(BaseModel):
    """Response for GDPR deletion request."""
    request_id: int
    status: str
    message: str
    scheduled_completion: datetime | None = None


class AuditLogEntry(BaseModel):
    """Single audit log entry."""
    id: int
    event_type: str
    event_time: datetime
    ip_address: str | None
    resource_type: str | None
    resource_id: str | None
    action: str | None
    status: str
    details: dict | None


class AuditLogsResponse(BaseModel):
    """Response for audit logs request."""
    logs: list[AuditLogEntry]
    total: int
    limit: int
    offset: int


@router.post("/gdpr/export", response_model=GDPRExportResponse)
async def request_data_export(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
):
    """
    Request a GDPR data export (right to data portability).

    Creates a JSON file containing all your personal data stored in the system.
    The export will be available for download for 24 hours.
    """
    # Check for existing pending export request
    existing = await db.execute(
        select(GDPRRequest).where(
            GDPRRequest.user_id == current_user.id,
            GDPRRequest.request_type == "export",
            GDPRRequest.status == "pending",
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You already have a pending export request. Please wait for it to complete.",
        )

    # Create the export request
    gdpr_request = GDPRRequest(
        user_id=current_user.id,
        request_type="export",
        status="processing",
    )
    db.add(gdpr_request)
    await db.commit()
    await db.refresh(gdpr_request)

    # Log the request
    await log_gdpr_event(
        event_type=AuditEventType.GDPR_EXPORT_REQUEST,
        user_id=current_user.id,
        user_email=current_user.email,
        request_type="export",
        db=db,
    )

    # Collect all user data
    user_data = await _collect_user_data(current_user.id, db)

    # Generate export file
    export_json = json.dumps(user_data, indent=2, default=str)
    export_key = f"gdpr-exports/{current_user.id}/{secrets.token_hex(8)}.json"

    # Upload to storage
    await storage_service.upload_file(
        key=export_key,
        data=export_json.encode(),
        content_type="application/json",
    )

    # Generate download URL
    expires_at = datetime.utcnow() + timedelta(hours=24)
    download_url = await storage_service.get_presigned_download_url(
        key=export_key,
        expires_in=86400,  # 24 hours
        filename=f"gdpr_export_{current_user.id}.json",
    )

    # Update request status
    gdpr_request.status = "completed"
    gdpr_request.completed_at = datetime.utcnow()
    gdpr_request.export_file_key = export_key
    gdpr_request.export_expires_at = expires_at
    await db.commit()

    # Log completion
    await log_gdpr_event(
        event_type=AuditEventType.GDPR_EXPORT_COMPLETE,
        user_id=current_user.id,
        user_email=current_user.email,
        request_type="export",
        details={"export_key": export_key},
        db=db,
    )

    return GDPRExportResponse(
        request_id=gdpr_request.id,
        status="completed",
        message="Your data export is ready for download.",
        download_url=download_url,
        expires_at=expires_at,
    )


@router.post("/gdpr/delete", response_model=GDPRDeleteResponse)
async def request_data_deletion(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
):
    """
    Request GDPR data deletion (right to be forgotten).

    This will schedule deletion of all your personal data from the system.
    Note: Some data may be retained for legal/compliance purposes.
    """
    # Check for existing pending deletion request
    existing = await db.execute(
        select(GDPRRequest).where(
            GDPRRequest.user_id == current_user.id,
            GDPRRequest.request_type == "delete",
            GDPRRequest.status.in_(["pending", "processing"]),
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You already have a pending deletion request.",
        )

    # Create the deletion request
    gdpr_request = GDPRRequest(
        user_id=current_user.id,
        request_type="delete",
        status="pending",
        notes="Scheduled for processing. User data will be anonymized.",
    )
    db.add(gdpr_request)
    await db.commit()
    await db.refresh(gdpr_request)

    # Log the request
    await log_gdpr_event(
        event_type=AuditEventType.GDPR_DELETE_REQUEST,
        user_id=current_user.id,
        user_email=current_user.email,
        request_type="delete",
        db=db,
    )

    # Schedule completion (immediate for now, could be delayed for review)
    scheduled_completion = datetime.utcnow() + timedelta(hours=24)

    return GDPRDeleteResponse(
        request_id=gdpr_request.id,
        status="pending",
        message="Your deletion request has been received. Your data will be anonymized within 24 hours.",
        scheduled_completion=scheduled_completion,
    )


@router.get("/gdpr/requests")
async def get_gdpr_requests(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    db: AsyncSession = Depends(get_db),
):
    """
    Get all your GDPR requests (exports and deletions).
    """
    result = await db.execute(
        select(GDPRRequest)
        .where(GDPRRequest.user_id == current_user.id)
        .order_by(GDPRRequest.requested_at.desc())
    )
    requests = result.scalars().all()

    return {
        "requests": [
            {
                "id": r.id,
                "type": r.request_type,
                "status": r.status,
                "requested_at": r.requested_at,
                "completed_at": r.completed_at,
            }
            for r in requests
        ]
    }


@router.get("/audit-logs", response_model=AuditLogsResponse)
async def get_my_audit_logs(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    event_type: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """
    Get your audit logs.

    Shows all recorded actions associated with your account.
    """
    # Get total count
    count_query = select(func.count(AuditLog.id)).where(AuditLog.user_id == current_user.id)
    if event_type:
        count_query = count_query.where(AuditLog.event_type == event_type)
    total_result = await db.execute(count_query)
    total = total_result.scalar() or 0

    # Get logs
    logs = await get_user_audit_logs(
        user_id=current_user.id,
        limit=limit,
        offset=offset,
        event_type=event_type,
        db=db,
    )

    return AuditLogsResponse(
        logs=[
            AuditLogEntry(
                id=log.id,
                event_type=log.event_type,
                event_time=log.event_time,
                ip_address=log.ip_address,
                resource_type=log.resource_type,
                resource_id=log.resource_id,
                action=log.action,
                status=log.status,
                details=log.details,
            )
            for log in logs
        ],
        total=total,
        limit=limit,
        offset=offset,
    )


async def _collect_user_data(user_id: UUID, db: AsyncSession) -> dict:
    """
    Collect all user data for GDPR export.
    """
    # Get user profile
    user_result = await db.execute(select(User).where(User.id == user_id))
    user = user_result.scalar_one_or_none()

    user_profile = None
    if user:
        user_profile = {
            "id": str(user.id),
            "email": user.email,
            "name": user.name,
            "domain": user.domain,
            "created_at": user.created_at.isoformat() if user.created_at else None,
            "updated_at": user.updated_at.isoformat() if user.updated_at else None,
        }

    # Get file operations
    file_ops_result = await db.execute(
        select(FileOperation)
        .where(FileOperation.user_id == user_id)
        .order_by(FileOperation.created_at.desc())
    )
    file_operations = [
        {
            "id": op.id,
            "operation_type": op.operation_type,
            "status": op.status,
            "input_filename": op.input_filename,
            "output_filename": op.output_filename,
            "created_at": op.created_at.isoformat() if op.created_at else None,
        }
        for op in file_ops_result.scalars()
    ]

    # Get AI usage
    ai_result = await db.execute(
        select(AIServiceUsage)
        .where(AIServiceUsage.user_id == user_id)
        .order_by(AIServiceUsage.created_at.desc())
    )
    ai_usage = [
        {
            "id": usage.id,
            "operation_type": usage.operation_type,
            "model": usage.model,
            "success": usage.success,
            "created_at": usage.created_at.isoformat() if usage.created_at else None,
        }
        for usage in ai_result.scalars()
    ]

    # Get stored files
    files_result = await db.execute(
        select(StoredFile)
        .where(StoredFile.user_id == user_id)
        .order_by(StoredFile.created_at.desc())
    )
    stored_files = [
        {
            "id": str(f.id),
            "original_filename": f.original_filename,
            "content_type": f.content_type,
            "size": f.size,
            "created_at": f.created_at.isoformat() if f.created_at else None,
        }
        for f in files_result.scalars()
    ]

    # Get audit logs (limited for privacy)
    audit_result = await db.execute(
        select(AuditLog)
        .where(AuditLog.user_id == user_id)
        .order_by(AuditLog.event_time.desc())
        .limit(1000)
    )
    audit_logs = [
        {
            "id": log.id,
            "event_type": log.event_type,
            "event_time": log.event_time.isoformat() if log.event_time else None,
            "status": log.status,
        }
        for log in audit_result.scalars()
    ]

    return {
        "export_date": datetime.utcnow().isoformat(),
        "user_profile": user_profile,
        "file_operations": file_operations,
        "ai_usage": ai_usage,
        "stored_files": stored_files,
        "audit_logs": audit_logs,
    }
