import pytest
from fastapi.testclient import TestClient

from poise.config.settings import Settings
from poise.interfaces.api.app import create_app


@pytest.fixture
def client() -> TestClient:
    return TestClient(create_app(Settings(ui_enabled=False)))
