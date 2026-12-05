"""Liveness and readiness probes for Docker, Hugging Face and load balancers."""

from fastapi import APIRouter

import poise

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live")
def live() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/ready")
def ready() -> dict[str, str]:
    # Extend with dependency checks (LLM provider, storage) once adapters exist.
    return {"status": "ok", "version": poise.__version__}
