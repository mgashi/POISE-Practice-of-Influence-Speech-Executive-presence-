"""Version 1 of the public API. Pillar routers are included here as they are built."""

from fastapi import APIRouter

router = APIRouter()


@router.get("/pillars", tags=["pillars"])
def list_pillars() -> list[dict[str, str]]:
    return [
        {"id": "negotiation", "title": "Negotiation Arena", "dimension": "outcome"},
        {"id": "composure", "title": "Calm and Slow", "dimension": "composure"},
        {"id": "leadership", "title": "Leader Voice", "dimension": "presence"},
    ]
