from contextlib import asynccontextmanager

import redis.asyncio as redis
from fastapi import FastAPI, Request
from sqlalchemy import text

from app.api.v1.router import router as api_v1_router
from app.auth.router import router as auth_router
from app.core.config import get_settings
from app.core.database import Base, engine
from app.models.user import User  # noqa: F401 - imported for table creation
from app.models.upload import UploadSession, UploadChunk, StoredFile  # noqa: F401
from app.models.usage import FileOperation, AIServiceUsage, DailyUsageSummary  # noqa: F401
from app.models.audit import AuditLog, GDPRRequest  # noqa: F401
from app.services.storage import storage_service

settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Initialize Redis
    app.state.redis = redis.from_url(settings.redis_url, decode_responses=True)

    # Create database tables
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

    # Ensure MinIO bucket exists
    try:
        await storage_service.ensure_bucket_exists()
    except Exception as e:
        print(f"Warning: Could not ensure MinIO bucket exists: {e}")

    yield

    # Cleanup
    if app.state.redis:
        await app.state.redis.close()
    await engine.dispose()


app = FastAPI(
    title=settings.app_name,
    lifespan=lifespan,
)

app.include_router(auth_router)
app.include_router(api_v1_router, prefix=settings.api_v1_prefix)


@app.get("/")
async def root(request: Request):
    """Root endpoint - shows auth status and links."""
    session_cookie = request.cookies.get("session")

    if session_cookie:
        # Check if user is authenticated
        try:
            from app.auth.session import SessionManager
            session_mgr = SessionManager(request.app.state.redis, settings.session_secret)
            session_id = session_mgr.verify_session_id(session_cookie)
            if session_id:
                session_data = await session_mgr.get_session(session_id)
                if session_data:
                    return {
                        "message": "Welcome to Media Toolkit",
                        "authenticated": True,
                        "user": {
                            "email": session_data.get("email"),
                            "name": session_data.get("name"),
                        },
                        "endpoints": {
                            "user_info": "/auth/me",
                            "logout": "/auth/logout",
                            "api": "/api/v1/",
                            "health": "/health",
                        }
                    }
        except Exception:
            pass

    return {
        "message": "Welcome to Media Toolkit",
        "authenticated": False,
        "endpoints": {
            "login": "/auth/login",
            "api": "/api/v1/",
            "health": "/health",
        }
    }


@app.get("/health")
async def health_check():
    health = {
        "status": "ok",
        "services": {
            "api": "ok",
            "database": "unknown",
            "redis": "unknown",
        }
    }

    # Check PostgreSQL
    try:
        async with engine.connect() as conn:
            await conn.execute(text("SELECT 1"))
        health["services"]["database"] = "ok"
    except Exception as e:
        health["services"]["database"] = f"error: {str(e)}"
        health["status"] = "degraded"

    # Check Redis
    try:
        redis_client = app.state.redis
        if redis_client:
            await redis_client.ping()
            health["services"]["redis"] = "ok"
        else:
            health["services"]["redis"] = "not initialized"
            health["status"] = "degraded"
    except Exception as e:
        health["services"]["redis"] = f"error: {str(e)}"
        health["status"] = "degraded"

    return health
