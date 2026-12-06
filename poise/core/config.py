"""Application settings, read only from environment variables (prefix ``POISE_``) and ``.env``."""

from __future__ import annotations

from enum import Enum
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(str, Enum):
    LOCAL = "local"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="POISE_", env_file=".env", extra="ignore")

    environment: Environment = Environment.LOCAL
    log_level: str = "INFO"
    ui_enabled: bool = True
    port: int = 7860


@lru_cache
def get_settings() -> Settings:
    return Settings()
