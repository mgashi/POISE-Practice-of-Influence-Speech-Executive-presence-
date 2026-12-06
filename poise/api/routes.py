"""HTTP routes. Thin layer: validates input, calls poise.core, returns public data only."""

from __future__ import annotations

from fastapi import APIRouter

import poise

router = APIRouter()

PILLARS = [
    {"id": "negotiation", "title": "Negotiation Arena"},
    {"id": "calm", "title": "Calm & Slow"},
    {"id": "leader", "title": "Leader Voice"},
]


@router.get("/health", tags=["health"])
@router.get("/health/live", tags=["health"], include_in_schema=False)
@router.get("/health/ready", tags=["health"], include_in_schema=False)
def health() -> dict[str, str]:
    return {"status": "ok", "version": poise.__version__}


@router.get("/api/pillars", tags=["pillars"])
def list_pillars() -> list[dict[str, str]]:
    return PILLARS
