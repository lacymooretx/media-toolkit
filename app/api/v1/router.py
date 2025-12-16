from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.v1.ai import router as ai_router
from app.api.v1.analytics import router as analytics_router
from app.api.v1.feedback import router as feedback_router
from app.api.v1.images import router as images_router
from app.api.v1.pdfs import router as pdfs_router
from app.api.v1.security import router as security_router
from app.api.v1.uploads import router as uploads_router
from app.api.v1.videos import router as videos_router
from app.auth.dependencies import get_current_user
from app.auth.schemas import UserInfo

router = APIRouter()
router.include_router(uploads_router)
router.include_router(images_router)
router.include_router(pdfs_router)
router.include_router(videos_router)
router.include_router(ai_router)
router.include_router(analytics_router)
router.include_router(security_router)
router.include_router(feedback_router)


@router.get("/")
async def api_info():
    return {
        "name": "Media Toolkit API",
        "version": "1.0.0",
        "status": "operational",
    }


@router.get("/protected")
async def protected_route(
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Example protected endpoint.
    Requires authentication to access.
    """
    return {
        "message": "You have access to this protected resource",
        "user": {
            "id": str(current_user.id),
            "email": current_user.email,
            "name": current_user.name,
            "domain": current_user.domain,
        },
    }
