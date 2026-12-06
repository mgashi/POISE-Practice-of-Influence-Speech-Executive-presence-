"""POISE entry point.

One file serves every target:
  * Hugging Face Space (Gradio SDK runs ``python main.py``)
  * local development (``python main.py``)
  * Docker (``CMD ["python", "main.py"]``)
"""

from __future__ import annotations

from typing import cast

import gradio as gr
import uvicorn
from fastapi import FastAPI

import poise
from poise.api.routes import router
from poise.core.config import Settings, get_settings
from poise.ui.app import build_ui


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = FastAPI(
        title="POISE API",
        version=poise.__version__,
        description="Practice of Influence, Speech & Executive presence",
    )
    app.include_router(router)
    if settings.ui_enabled:
        app = cast(FastAPI, gr.mount_gradio_app(app, build_ui(), path="/", ssr_mode=False))
    return app


if __name__ == "__main__":
    settings = get_settings()
    uvicorn.run(create_app(settings), host="0.0.0.0", port=settings.port)
