from __future__ import annotations

import os

# Tests never touch real models, LLMs or the Hub. Set before poise modules are imported.
os.environ["POISE_SPEECH_BACKEND"] = "fake"
os.environ["POISE_LLM_BACKEND"] = "fake"
os.environ.pop("POISE_DATASET_REPO", None)
os.environ.pop("HF_TOKEN", None)

import pytest
from fastapi.testclient import TestClient

from main import create_app
from poise.core.config import Settings


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(ui_enabled=False)))
