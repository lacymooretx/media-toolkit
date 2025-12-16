from functools import lru_cache
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    # Application
    app_name: str = "Media Toolkit"
    debug: bool = False
    api_v1_prefix: str = "/api/v1"

    # Database
    postgres_host: str = "db"
    postgres_port: int = 5432
    postgres_user: str = "media_toolkit"
    postgres_password: str = ""
    postgres_db: str = "media_toolkit"

    @property
    def database_url(self) -> str:
        return (
            f"postgresql+asyncpg://{self.postgres_user}:{self.postgres_password}"
            f"@{self.postgres_host}:{self.postgres_port}/{self.postgres_db}"
        )

    # Redis
    redis_url: str = "redis://redis:6379"

    # Entra ID (Azure AD) Authentication
    azure_client_id: str = ""
    azure_client_secret: str = ""
    azure_redirect_uri: str = "http://localhost/auth/callback"

    # Session
    session_secret: str = "change-me-in-production"

    # Domain allowlist (comma-separated)
    allowed_domains: str = "aspendora.com,3endt.com,ir100.com"

    # MinIO / S3 Storage
    minio_endpoint: str = "minio:9000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "media-toolkit"
    minio_secure: bool = False
    minio_public_url: str = ""  # Public URL for presigned downloads (e.g., https://example.com/storage)

    # Upload settings
    max_upload_size: int = 10 * 1024 * 1024 * 1024  # 10GB
    chunk_size: int = 10 * 1024 * 1024  # 10MB chunks
    upload_expiry_hours: int = 24  # Upload sessions expire after 24 hours

    # Google Gemini AI
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.0-flash-exp"  # Supports image generation

    # Security
    encryption_key: str = ""  # Fernet key for encrypting sensitive data

    # GitHub (for feedback/issues)
    github_token: str = ""  # Personal access token with 'repo' scope
    github_repo: str = "lacymooretx/media-toolkit"  # owner/repo format

    @property
    def allowed_domains_list(self) -> list[str]:
        """Parse comma-separated domains into a list."""
        return [d.strip().lower() for d in self.allowed_domains.split(",") if d.strip()]

    class Config:
        env_file = ".env"
        extra = "ignore"


@lru_cache
def get_settings() -> Settings:
    return Settings()
