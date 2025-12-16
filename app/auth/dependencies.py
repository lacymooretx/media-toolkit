"""
Authentication dependencies for FastAPI routes.
"""

from typing import Annotated
from uuid import UUID

from fastapi import Cookie, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.schemas import UserInfo
from app.auth.session import SessionManager
from app.core.database import get_db
from app.models.user import User


async def get_session_manager(request: Request) -> SessionManager:
    """Get the session manager from app state."""
    redis_client = request.app.state.redis
    return SessionManager(redis_client)


async def get_current_user(
    request: Request,
    session_manager: Annotated[SessionManager, Depends(get_session_manager)],
    db: Annotated[AsyncSession, Depends(get_db)],
    session: str | None = Cookie(None, alias="session"),
) -> UserInfo:
    """
    Get the current authenticated user.
    Raises 401 if not authenticated.
    """
    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Not authenticated",
        )

    # Verify and extract session ID
    session_id = session_manager.verify_session_id(session)
    if not session_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session",
        )

    # Get session data from Redis
    session_data = await session_manager.get_session(session_id)
    if not session_data:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session not found",
        )

    # Get user from database
    user_id = UUID(session_data["user_id"])
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found",
        )

    # Refresh session TTL on activity
    await session_manager.refresh_session(session_id)

    return UserInfo(
        id=user.id,
        email=user.email,
        name=user.name,
        domain=user.domain,
        tenant_id=user.tenant_id,
        created_at=user.created_at,
    )


async def get_current_user_optional(
    request: Request,
    session_manager: Annotated[SessionManager, Depends(get_session_manager)],
    db: Annotated[AsyncSession, Depends(get_db)],
    session: str | None = Cookie(None, alias="session"),
) -> UserInfo | None:
    """
    Get the current user if authenticated, otherwise return None.
    Does not raise exceptions.
    """
    if not session:
        return None

    session_id = session_manager.verify_session_id(session)
    if not session_id:
        return None

    session_data = await session_manager.get_session(session_id)
    if not session_data:
        return None

    user_id = UUID(session_data["user_id"])
    result = await db.execute(select(User).where(User.id == user_id))
    user = result.scalar_one_or_none()

    if not user:
        return None

    await session_manager.refresh_session(session_id)

    return UserInfo(
        id=user.id,
        email=user.email,
        name=user.name,
        domain=user.domain,
        tenant_id=user.tenant_id,
        created_at=user.created_at,
    )
