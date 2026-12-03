"""Runtime configuration, read from SGDS_* environment variables."""

from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="SGDS_", env_file=".env", extra="ignore")

    app_name: str = "SPICE GUI Document Server"
    database_url: str = "sqlite+aiosqlite:///./sgds.db"
    storage_dir: Path = Path("./storage")
    frontend_dir: Path = Path("./server_front/build")

    # Session cookies are HttpOnly + SameSite=Lax. Enable `secure_cookies` when
    # the server is behind HTTPS; localhost development keeps it off.
    secure_cookies: bool = False
    session_days: int = 7

    default_lock_ttl: int = 180
    max_lock_ttl: int = 86_400
    max_upload_mb: int = 2048
    event_poll_seconds: float = 2.0

    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def max_upload_bytes(self) -> int:
        return self.max_upload_mb * 1024 * 1024

    @property
    def cors_origin_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
