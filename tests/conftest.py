from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from main import create_app
from poise.core.config import Settings


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(ui_enabled=False)))
