"""POISE entry point.

One file serves every target:
  * Hugging Face Space (Gradio SDK runs ``python main.py``)
  * local development (``python main.py``)
  * Docker (``CMD ["python", "main.py"]``)

``POISE_SERVE_MODE``:
  * ``mounted`` (default): FastAPI app with the REST API, Gradio UI mounted at "/"
  * ``gradio``: plain ``demo.launch()`` with the API as Gradio endpoints; fallback in case
    ZeroGPU does not accept the mounted setup
"""

from __future__ import annotations

import atexit
from typing import cast

import gradio as gr
import uvicorn
from fastapi import FastAPI

import poise
from poise.api.gradio_api import register_gradio_api
from poise.api.routes import router
from poise.core import speech
from poise.core.config import Settings, get_settings
from poise.core.llm import build_llm
from poise.core.logging import configure_logging, get_logger, log_event
from poise.core.service import PoiseService
from poise.core.storage import build_storage
from poise.ui.app import build_ui

logger = get_logger("main")


def build_service(settings: Settings) -> PoiseService:
    storage = build_storage(settings)
    if storage is not None:
        atexit.register(storage.flush)  # push pending sessions on shutdown
    return PoiseService(
        settings,
        build_llm(settings),
        transcriber=speech.transcribe if speech.is_available() else None,
        sink=storage,
    )


def create_app(settings: Settings | None = None, service: PoiseService | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    service = service or build_service(settings)
    app = FastAPI(
        title="POISE API",
        version=poise.__version__,
        description="Practice of Influence, Speech & Executive presence",
    )
    app.state.service = service
    app.include_router(router)
    if settings.ui_enabled:
        demo = build_ui(service, settings, speech_available=speech.is_available())
        app = cast(FastAPI, gr.mount_gradio_app(app, demo, path="/", ssr_mode=False))
    return app


def create_demo(settings: Settings | None = None) -> gr.Blocks:
    """Gradio-only app for POISE_SERVE_MODE=gradio."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    service = build_service(settings)
    demo = build_ui(service, settings, speech_available=speech.is_available())
    register_gradio_api(demo, service)
    return demo


def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    log_event(
        logger,
        "startup",
        mode=settings.serve_mode,
        environment=settings.environment.value,
        zero_gpu=speech.on_zero_gpu(),
        speech=speech.is_available(),
        llm_model=settings.llm_model,
        storage=bool(settings.dataset_repo),
    )
    if settings.serve_mode == "gradio":
        create_demo(settings).launch(
            server_name="0.0.0.0", server_port=settings.port, ssr_mode=False
        )
    else:
        uvicorn.run(create_app(settings), host="0.0.0.0", port=settings.port)


if __name__ == "__main__":
    main()
