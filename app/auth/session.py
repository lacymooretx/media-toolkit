"""
Session management using Redis and signed cookies.
"""

import json
import secrets
from datetime import timedelta
from uuid import UUID

import redis.asyncio as redis
from itsdangerous import BadSignature, URLSafeTimedSerializer

from app.core.config import get_settings


class SessionManager:
    """Manages user sessions with Redis storage and signed cookies."""

    SESSION_PREFIX = "session:"
    AUTH_STATE_PREFIX = "auth_state:"
    SESSION_TTL = timedelta(days=7)
    AUTH_STATE_TTL = timedelta(minutes=10)

    def __init__(self, redis_client: redis.Redis):
        self.redis = redis_client
        self.settings = get_settings()
        self._serializer: URLSafeTimedSerializer | None = None

    @property
    def serializer(self) -> URLSafeTimedSerializer:
        if self._serializer is None:
            self._serializer = URLSafeTimedSerializer(self.settings.session_secret)
        return self._serializer

    def sign_session_id(self, session_id: str) -> str:
        """Sign a session ID for use in cookies."""
        return self.serializer.dumps(session_id)

    def verify_session_id(self, signed_value: str, max_age: int | None = None) -> str | None:
        """Verify and extract session ID from signed cookie value."""
        try:
            if max_age is None:
                max_age = int(self.SESSION_TTL.total_seconds())
            return self.serializer.loads(signed_value, max_age=max_age)
        except BadSignature:
            return None

    async def create_session(self, user_id: UUID, user_data: dict) -> str:
        """Create a new session and store in Redis."""
        session_id = secrets.token_urlsafe(32)
        key = f"{self.SESSION_PREFIX}{session_id}"

        session_data = {
            "user_id": str(user_id),
            **user_data,
        }

        await self.redis.setex(
            key,
            self.SESSION_TTL,
            json.dumps(session_data),
        )

        return session_id

    async def get_session(self, session_id: str) -> dict | None:
        """Retrieve session data from Redis."""
        key = f"{self.SESSION_PREFIX}{session_id}"
        data = await self.redis.get(key)

        if data is None:
            return None

        return json.loads(data)

    async def delete_session(self, session_id: str) -> None:
        """Delete a session from Redis."""
        key = f"{self.SESSION_PREFIX}{session_id}"
        await self.redis.delete(key)

    async def refresh_session(self, session_id: str) -> bool:
        """Extend session TTL."""
        key = f"{self.SESSION_PREFIX}{session_id}"
        return await self.redis.expire(key, self.SESSION_TTL)

    # Auth state management (for OAuth CSRF protection)

    async def store_auth_state(self, state: str, data: dict) -> None:
        """Store OAuth state parameter temporarily."""
        key = f"{self.AUTH_STATE_PREFIX}{state}"
        await self.redis.setex(
            key,
            self.AUTH_STATE_TTL,
            json.dumps(data),
        )

    async def get_auth_state(self, state: str) -> dict | None:
        """Retrieve and delete OAuth state (one-time use)."""
        key = f"{self.AUTH_STATE_PREFIX}{state}"
        data = await self.redis.get(key)

        if data is None:
            return None

        # Delete after retrieval (one-time use)
        await self.redis.delete(key)

        return json.loads(data)
