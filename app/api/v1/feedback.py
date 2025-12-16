"""
Feedback API endpoint - creates GitHub issues from user feedback.
"""

from typing import Annotated

import httpx
from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field

from app.auth.dependencies import get_current_user
from app.auth.schemas import UserInfo
from app.core.config import get_settings

router = APIRouter(prefix="/feedback", tags=["feedback"])
settings = get_settings()


class FeedbackRequest(BaseModel):
    """User feedback submission."""
    title: str = Field(..., min_length=5, max_length=100, description="Brief summary")
    description: str = Field(..., min_length=10, max_length=2000, description="Detailed feedback")
    feedback_type: str = Field(default="feedback", description="Type: bug, feature, feedback")


class FeedbackResponse(BaseModel):
    """Response after feedback submission."""
    success: bool
    issue_number: int | None = None
    issue_url: str | None = None
    message: str


@router.post("", response_model=FeedbackResponse)
async def submit_feedback(
    request: FeedbackRequest,
    current_user: Annotated[UserInfo, Depends(get_current_user)],
):
    """
    Submit feedback which creates a GitHub issue.

    Requires authentication. User info is included in the issue for context.
    """
    if not settings.github_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Feedback system not configured",
        )

    # Build issue body with user context
    type_labels = {
        "bug": "bug",
        "feature": "enhancement",
        "feedback": "feedback",
    }
    label = type_labels.get(request.feedback_type, "feedback")

    issue_body = f"""{request.description}

---
**Submitted by:** {current_user.name} ({current_user.email})
**Type:** {request.feedback_type}
**Domain:** {current_user.domain}
"""

    # Create GitHub issue via API
    github_api_url = f"https://api.github.com/repos/{settings.github_repo}/issues"

    async with httpx.AsyncClient() as client:
        response = await client.post(
            github_api_url,
            headers={
                "Authorization": f"Bearer {settings.github_token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            },
            json={
                "title": f"[{request.feedback_type.upper()}] {request.title}",
                "body": issue_body,
                "labels": [label, "user-feedback"],
            },
        )

    if response.status_code == 201:
        issue_data = response.json()
        return FeedbackResponse(
            success=True,
            issue_number=issue_data["number"],
            issue_url=issue_data["html_url"],
            message="Thank you for your feedback!",
        )
    else:
        # Log error but don't expose GitHub API errors to user
        print(f"GitHub API error: {response.status_code} - {response.text}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to submit feedback. Please try again later.",
        )


@router.get("/enabled")
async def feedback_enabled():
    """Check if feedback system is configured."""
    return {"enabled": bool(settings.github_token)}
