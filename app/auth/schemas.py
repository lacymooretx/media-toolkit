from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, EmailStr


class UserInfo(BaseModel):
    id: UUID
    email: EmailStr
    name: str | None = None
    domain: str
    tenant_id: str
    created_at: datetime

    class Config:
        from_attributes = True


class AuthState(BaseModel):
    """Stored in Redis during OAuth flow."""
    nonce: str
    redirect_uri: str
    created_at: float


class TokenData(BaseModel):
    """Extracted from ID token."""
    sub: str  # Subject (unique user ID from Azure)
    email: str
    name: str | None = None
    tenant_id: str
    domain: str


class AuthError(BaseModel):
    error: str
    error_description: str | None = None
