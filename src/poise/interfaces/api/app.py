"""FastAPI application factory.

Run locally:  uvicorn poise.interfaces.api.app:create_app --factory --reload --port 7860
"""

from fastapi import FastAPI

import poise
from poise.config.container import build_container
from poise.config.settings import Settings, get_settings
from poise.interfaces.api.routers import health, v1


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="POISE API",
        version=poise.__version__,
        description="Practice of Influence, Speech & Executive presence",
    )
    app.state.container = build_container(settings)

    app.include_router(health.router)
    app.include_router(v1.router, prefix="/api/v1")

    if settings.ui_enabled:
        from poise.interfaces.ui.gradio_app import mount_ui

        app = mount_ui(app)
    return app
