"""
Multi-tenant Entra ID (Azure AD) authentication.

Uses MSAL for OAuth2/OIDC with domain allowlist validation.
"""

import secrets
import time
from urllib.parse import urlencode

import msal
from jose import jwt
from jose.exceptions import JWTError

from app.auth.schemas import AuthState, TokenData
from app.core.config import get_settings


class EntraAuth:
    """Handles Entra ID OAuth2 authentication flow."""

    # Microsoft's common endpoint for multi-tenant apps
    AUTHORITY = "https://login.microsoftonline.com/common"
    # Use User.Read scope - MSAL automatically adds openid, profile, offline_access
    SCOPES = ["User.Read"]

    def __init__(self):
        self.settings = get_settings()
        self._msal_app: msal.ConfidentialClientApplication | None = None

    @property
    def msal_app(self) -> msal.ConfidentialClientApplication:
        if self._msal_app is None:
            self._msal_app = msal.ConfidentialClientApplication(
                client_id=self.settings.azure_client_id,
                client_credential=self.settings.azure_client_secret,
                authority=self.AUTHORITY,
            )
        return self._msal_app

    def get_auth_url(self, state: str) -> str:
        """Generate the authorization URL for login redirect."""
        auth_url = self.msal_app.get_authorization_request_url(
            scopes=self.SCOPES,
            state=state,
            redirect_uri=self.settings.azure_redirect_uri,
        )
        return auth_url

    async def exchange_code_for_tokens(
        self, code: str
    ) -> dict | None:
        """Exchange authorization code for tokens."""
        result = self.msal_app.acquire_token_by_authorization_code(
            code=code,
            scopes=self.SCOPES,
            redirect_uri=self.settings.azure_redirect_uri,
        )

        if "error" in result:
            return None

        return result

    def extract_user_info(self, token_result: dict) -> TokenData | None:
        """Extract user information from the ID token."""
        id_token = token_result.get("id_token_claims") or {}

        # Get user info from claims
        sub = id_token.get("sub") or id_token.get("oid")
        email = (
            id_token.get("email")
            or id_token.get("preferred_username")
            or id_token.get("upn")
        )
        name = id_token.get("name")
        tenant_id = id_token.get("tid")

        if not sub or not email or not tenant_id:
            return None

        # Extract domain from email
        domain = email.split("@")[-1].lower() if "@" in email else None
        if not domain:
            return None

        return TokenData(
            sub=sub,
            email=email.lower(),
            name=name,
            tenant_id=tenant_id,
            domain=domain,
        )

    def is_domain_allowed(self, domain: str) -> bool:
        """Check if the email domain is in the allowlist."""
        allowed = self.settings.allowed_domains_list
        return domain.lower() in allowed

    def generate_state(self) -> tuple[str, AuthState]:
        """Generate a secure state parameter for CSRF protection."""
        nonce = secrets.token_urlsafe(32)
        state = AuthState(
            nonce=nonce,
            redirect_uri="/",  # Could be customized per request
            created_at=time.time(),
        )
        return nonce, state

    def validate_state_age(self, state: AuthState, max_age_seconds: int = 600) -> bool:
        """Ensure the state hasn't expired (default: 10 minutes)."""
        return (time.time() - state.created_at) < max_age_seconds


# Singleton instance
entra_auth = EntraAuth()
