"""
Authentication routes for Entra ID OAuth2 flow.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.auth.dependencies import get_current_user, get_session_manager
from app.auth.entra import entra_auth
from app.auth.schemas import AuthError, UserInfo
from app.auth.session import SessionManager
from app.core.database import get_db
from app.models.user import User

router = APIRouter(prefix="/auth", tags=["authentication"])


@router.get("/login")
async def login(
    request: Request,
    session_manager: Annotated[SessionManager, Depends(get_session_manager)],
    next: str = Query(default="/", description="URL to redirect after login"),
):
    """
    Initiate Entra ID login.
    Redirects to Microsoft login page.
    """
    # Generate state for CSRF protection
    state, state_data = entra_auth.generate_state()

    # Store state in Redis with the intended redirect
    await session_manager.store_auth_state(
        state,
        {
            "nonce": state_data.nonce,
            "redirect_uri": next,
            "created_at": state_data.created_at,
        },
    )

    # Generate auth URL and redirect
    auth_url = entra_auth.get_auth_url(state)
    return RedirectResponse(url=auth_url, status_code=status.HTTP_302_FOUND)


@router.get("/callback")
async def callback(
    request: Request,
    session_manager: Annotated[SessionManager, Depends(get_session_manager)],
    db: Annotated[AsyncSession, Depends(get_db)],
    code: str | None = Query(default=None),
    state: str | None = Query(default=None),
    error: str | None = Query(default=None),
    error_description: str | None = Query(default=None),
):
    """
    Handle Entra ID OAuth callback.
    Validates response, creates/updates user, establishes session.
    """
    # Handle OAuth errors
    if error:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"OAuth error: {error} - {error_description}",
        )

    if not code or not state:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing code or state parameter",
        )

    # Verify state (CSRF protection)
    state_data = await session_manager.get_auth_state(state)
    if not state_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid or expired state. Please try logging in again.",
        )

    # Exchange code for tokens
    token_result = await entra_auth.exchange_code_for_tokens(code)
    if not token_result:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Failed to exchange authorization code",
        )

    # Extract user info from tokens
    user_info = entra_auth.extract_user_info(token_result)
    if not user_info:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not extract user information from token",
        )

    # Validate domain is allowed
    if not entra_auth.is_domain_allowed(user_info.domain):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=f"Access denied. The domain '{user_info.domain}' is not authorized to use this application.",
        )

    # Get or create user in database
    result = await db.execute(
        select(User).where(User.entra_user_id == user_info.sub)
    )
    user = result.scalar_one_or_none()

    if user:
        # Update existing user
        user.email = user_info.email
        user.name = user_info.name
        user.domain = user_info.domain
        user.tenant_id = user_info.tenant_id
    else:
        # Create new user
        user = User(
            entra_user_id=user_info.sub,
            email=user_info.email,
            name=user_info.name,
            domain=user_info.domain,
            tenant_id=user_info.tenant_id,
        )
        db.add(user)

    await db.commit()
    await db.refresh(user)

    # Create session
    session_id = await session_manager.create_session(
        user_id=user.id,
        user_data={
            "email": user.email,
            "name": user.name,
            "domain": user.domain,
        },
    )

    # Sign session ID for cookie
    signed_session = session_manager.sign_session_id(session_id)

    # Redirect to original destination with session cookie
    redirect_uri = state_data.get("redirect_uri", "/")
    response = RedirectResponse(url=redirect_uri, status_code=status.HTTP_302_FOUND)

    # Set httpOnly, secure cookie
    response.set_cookie(
        key="session",
        value=signed_session,
        httponly=True,
        secure=True,  # Requires HTTPS
        samesite="lax",
        max_age=7 * 24 * 60 * 60,  # 7 days
        path="/",
    )

    return response


@router.get("/logout")
async def logout(
    request: Request,
    session_manager: Annotated[SessionManager, Depends(get_session_manager)],
    session: str | None = None,
):
    """
    Log out the current user.
    Clears session and redirects to home.
    """
    # Get session cookie from request
    session_cookie = request.cookies.get("session")

    if session_cookie:
        session_id = session_manager.verify_session_id(session_cookie)
        if session_id:
            await session_manager.delete_session(session_id)

    # Clear cookie and redirect
    response = RedirectResponse(url="/", status_code=status.HTTP_302_FOUND)
    response.delete_cookie(key="session", path="/")

    return response


@router.get("/me", response_model=UserInfo)
async def get_me(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Get the current authenticated user's information.
    """
    return current_user


@router.get("/status")
async def auth_status(
    request: Request,
    session_manager: Annotated[SessionManager, Depends(get_session_manager)],
    db: Annotated[AsyncSession, Depends(get_db)],
):
    """
    Check authentication status without requiring auth.
    Useful for frontend to check if user is logged in.
    """
    session_cookie = request.cookies.get("session")

    if not session_cookie:
        return {"authenticated": False}

    session_id = session_manager.verify_session_id(session_cookie)
    if not session_id:
        return {"authenticated": False}

    session_data = await session_manager.get_session(session_id)
    if not session_data:
        return {"authenticated": False}

    return {
        "authenticated": True,
        "email": session_data.get("email"),
        "name": session_data.get("name"),
    }
