"""Application settings, loaded from environment variables (prefix ``POISE_``) and ``.env``."""

from enum import StrEnum
from functools import lru_cache

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(StrEnum):
    LOCAL = "local"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="POISE_", env_file=".env", extra="ignore")

    environment: Environment = Environment.LOCAL
    log_level: str = "INFO"
    ui_enabled: bool = True
    llm_provider: str = "fake"
    anthropic_api_key: SecretStr | None = None
    hf_token: SecretStr | None = None


@lru_cache
def get_settings() -> Settings:
    return Settings()
