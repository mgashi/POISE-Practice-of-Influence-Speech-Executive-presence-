"""Application settings, read only from environment variables and ``.env``.

All variables use the ``POISE_`` prefix, except ``HF_TOKEN`` which follows the Hugging Face
convention. Secrets are typed as ``SecretStr`` so they never appear in reprs or logs.
"""

from __future__ import annotations

from enum import Enum
from functools import lru_cache
from typing import Literal

from pydantic import AliasChoices, Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Environment(str, Enum):
    LOCAL = "local"
    STAGING = "staging"
    PRODUCTION = "production"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="POISE_", env_file=".env", extra="ignore", populate_by_name=True
    )

    # Runtime
    environment: Environment = Environment.LOCAL
    log_level: str = "INFO"
    ui_enabled: bool = True
    serve_mode: Literal["mounted", "gradio"] = "mounted"
    port: int = 7860

    # Secrets
    hf_token: SecretStr | None = Field(
        default=None, validation_alias=AliasChoices("HF_TOKEN", "POISE_HF_TOKEN")
    )

    # LLM (Hugging Face Inference Providers)
    llm_backend: str = "hf"  # "hf" | "fake"
    llm_model: str = "meta-llama/Llama-3.3-70B-Instruct"
    llm_provider: str = "auto"
    llm_temperature: float = Field(default=0.7, ge=0, le=2)
    llm_coach_temperature: float = Field(default=0.2, ge=0, le=2)
    llm_max_tokens: int = Field(default=600, gt=0)
    llm_timeout_s: float = Field(default=30.0, gt=0)
    llm_max_retries: int = Field(default=2, ge=0)

    # Speech
    speech_backend: str = "whisper"  # "whisper" | "fake"
    whisper_model: str | None = None  # default: large-v3-turbo on GPU, base on CPU
    gpu_duration_s: int = Field(default=30, gt=0, le=120)

    # Storage (private HF Dataset via CommitScheduler). Off unless dataset_repo is set.
    dataset_repo: str | None = None
    storage_every_min: float = Field(default=5, gt=0)
    storage_dir: str = "/tmp/poise-data"

    # Privacy
    store_audio: bool = False  # keep raw audio with stored sessions (off by default)

    # UI / queue (protects the GPU function)
    queue_concurrency: int = Field(default=2, ge=1)
    queue_max_size: int = Field(default=20, ge=1)

    # Sessions
    session_ttl_min: int = Field(default=60, gt=0)


@lru_cache
def get_settings() -> Settings:
    return Settings()
