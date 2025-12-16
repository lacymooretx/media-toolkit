"""
Audit logging model for security and compliance.

Tracks all significant operations for security monitoring,
debugging, and regulatory compliance (GDPR, etc.).
"""

from datetime import datetime
from uuid import UUID as PyUUID

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID, JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


class AuditEventType:
    """Audit event type constants."""

    # Authentication events
    AUTH_LOGIN = "auth.login"
    AUTH_LOGOUT = "auth.logout"
    AUTH_LOGIN_FAILED = "auth.login_failed"
    AUTH_TOKEN_REFRESH = "auth.token_refresh"

    # User events
    USER_CREATED = "user.created"
    USER_UPDATED = "user.updated"
    USER_DELETED = "user.deleted"

    # File operations
    FILE_UPLOAD = "file.upload"
    FILE_DOWNLOAD = "file.download"
    FILE_DELETE = "file.delete"
    FILE_CONVERT = "file.convert"

    # PDF operations
    PDF_MERGE = "pdf.merge"
    PDF_SPLIT = "pdf.split"
    PDF_EXTRACT = "pdf.extract"

    # Video operations
    VIDEO_EXTRACT_AUDIO = "video.extract_audio"
    VIDEO_SPLIT = "video.split"
    VIDEO_COMPRESS = "video.compress"

    # AI operations
    AI_GENERATE = "ai.generate"
    AI_EDIT = "ai.edit"
    AI_REMOVE_BG = "ai.remove_background"
    AI_DESCRIBE = "ai.describe"

    # GDPR events
    GDPR_EXPORT_REQUEST = "gdpr.export_request"
    GDPR_EXPORT_COMPLETE = "gdpr.export_complete"
    GDPR_DELETE_REQUEST = "gdpr.delete_request"
    GDPR_DELETE_COMPLETE = "gdpr.delete_complete"

    # Admin events
    ADMIN_VIEW_USER = "admin.view_user"
    ADMIN_VIEW_LOGS = "admin.view_logs"

    # Security events
    SECURITY_RATE_LIMITED = "security.rate_limited"
    SECURITY_INVALID_TOKEN = "security.invalid_token"
    SECURITY_FORBIDDEN = "security.forbidden"


class AuditLog(Base):
    """
    Audit log entry for tracking all significant operations.

    Designed for:
    - Security monitoring and incident investigation
    - Compliance reporting (GDPR, SOC2, etc.)
    - Usage analytics and debugging
    """

    __tablename__ = "audit_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Event identification
    event_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    event_time: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False, index=True
    )

    # Actor (who performed the action)
    user_id: Mapped[PyUUID | None] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=True, index=True
    )
    user_email: Mapped[str | None] = mapped_column(String(255), nullable=True)  # Masked for privacy

    # Request context
    ip_address: Mapped[str | None] = mapped_column(String(45), nullable=True)  # Supports IPv6
    ip_hash: Mapped[str | None] = mapped_column(String(16), nullable=True, index=True)  # For querying
    user_agent: Mapped[str | None] = mapped_column(String(512), nullable=True)
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)

    # Target (what was affected)
    resource_type: Mapped[str | None] = mapped_column(String(64), nullable=True)  # e.g., "file", "user"
    resource_id: Mapped[str | None] = mapped_column(String(255), nullable=True)  # e.g., file key, user ID

    # Event details
    action: Mapped[str | None] = mapped_column(String(64), nullable=True)  # e.g., "create", "delete"
    status: Mapped[str] = mapped_column(String(32), default="success", nullable=False)  # success, failure, error
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Additional context (flexible JSON for event-specific data)
    details: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Relationships
    user = relationship("User", backref="audit_logs")

    def __repr__(self) -> str:
        return f"<AuditLog {self.id}: {self.event_type} by {self.user_email}>"


class GDPRRequest(Base):
    """
    Track GDPR data requests (export and deletion).

    Required for GDPR compliance to track when users request
    their data or request deletion.
    """

    __tablename__ = "gdpr_requests"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)

    # Request details
    user_id: Mapped[PyUUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id"), nullable=False, index=True
    )
    request_type: Mapped[str] = mapped_column(String(32), nullable=False)  # "export" or "delete"
    status: Mapped[str] = mapped_column(String(32), default="pending", nullable=False)

    # Timestamps
    requested_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # For export requests
    export_file_key: Mapped[str | None] = mapped_column(String(512), nullable=True)
    export_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Audit trail
    processed_by: Mapped[str | None] = mapped_column(String(255), nullable=True)  # System or admin email
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Relationships
    user = relationship("User", backref="gdpr_requests")

    def __repr__(self) -> str:
        return f"<GDPRRequest {self.id}: {self.request_type} for user {self.user_id}>"
