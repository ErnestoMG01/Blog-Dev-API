from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import model_validator

DEFAULT_DATABASE_URL = "sqlite:///./blog_dev.db"


def normalize_postgres_url(url: str) -> str:
    """Normaliza cualquier URL de PostgreSQL al driver psycopg (v3)."""

    if url.startswith("postgres://"):
        return url.replace("postgres://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql+psycopg2://"):
        return url.replace("postgresql+psycopg2://", "postgresql+psycopg://", 1)
    if url.startswith("postgresql://"):
        return url.replace("postgresql://", "postgresql+psycopg://", 1)
    return url


class Settings(BaseSettings):
    # DATABASE_URL tiene prioridad. SUPABASE_DB_URL permite configurar la base
    # de Supabase sin reutilizar el nombre estándar de Render/SQLAlchemy.
    database_url: str = ""
    supabase_db_url: str = ""
    database_fallback_url: str = "sqlite:///./blog_dev_fallback.db"
    database_probe_seconds: int = 60
    database_connect_timeout: int = 5

    allowed_origins: str = (
        "http://localhost:5173,http://localhost:3000,http://localhost:8443,"
        "https://ernestomg01.github.io"
    )
    cors_origins: str | None = None
    admin_api_key: str = ""
    jwt_secret: str = ""
    jwt_expiration_minutes: int = 60
    max_upload_bytes: int = 5 * 1024 * 1024
    site_url: str = "https://ernestomg01.github.io/Blog-Dev"

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    @model_validator(mode="after")
    def resolve_database_url(self) -> "Settings":
        url = (self.database_url or self.supabase_db_url or DEFAULT_DATABASE_URL).strip()
        self.database_url = normalize_postgres_url(url)
        return self


settings = Settings()
