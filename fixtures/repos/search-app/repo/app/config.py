"""Settings read from environment variables."""

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    database_url: str
    smtp_host: str
    token_secret: str
    retry_attempts: int


def load_settings():
    """Read every setting from the environment, with defaults for local development."""
    return Settings(
        database_url=os.environ.get("DATABASE_URL", "sqlite:///shop.db"),
        smtp_host=os.environ.get("SMTP_HOST", "localhost"),
        token_secret=os.environ.get("TOKEN_SECRET", "dev-secret"),
        retry_attempts=int(os.environ.get("RETRY_ATTEMPTS", "3")),
    )
