"""HTTP routes. Thin layer over PoiseService: validate input, map errors, return public data.

Voice answers over HTTP are accepted only when the app is not on ZeroGPU: ZeroGPU allocates
the GPU per visitor through Gradio's request context, so on the Space voice goes through the
Gradio UI and the API takes text turns.
"""

from __future__ import annotations

import shutil
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, File, HTTPException, Request, UploadFile
from pydantic import BaseModel, Field

import poise
from poise.core import speech
from poise.core.agents.models import PublicRole
from poise.core.drills import Drill
from poise.core.models import Pillar
from poise.core.service import PoiseService, SessionResult
from poise.core.session import PublicSessionView, SessionNotFoundError

router = APIRouter()

PILLARS = [
    {"id": Pillar.NEGOTIATION.value, "title": "Negotiation Arena"},
    {"id": Pillar.CALM.value, "title": "Calm & Slow"},
    {"id": Pillar.LEADER.value, "title": "Leader Voice"},
]


def get_service(request: Request) -> PoiseService:
    service: PoiseService = request.app.state.service
    return service


Service = Annotated[PoiseService, Depends(get_service)]


@contextmanager
def _errors() -> Iterator[None]:
    try:
        yield
    except SessionNotFoundError as exc:
        raise HTTPException(404, "Session not found or expired") from exc
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(503, str(exc)) from exc


class StartSession(BaseModel):
    pillar: Pillar
    role_id: str | None = Field(default=None, description="Required for negotiation")
    drill_id: str | None = Field(default=None, description="Required for calm / leader")


class TextTurn(BaseModel):
    session_id: str
    text: str = Field(min_length=1, max_length=4000)


class SessionRef(BaseModel):
    session_id: str


# --- health & catalogue ----------------------------------------------------------------------


@router.get("/health", tags=["health"])
@router.get("/health/live", tags=["health"], include_in_schema=False)
@router.get("/health/ready", tags=["health"], include_in_schema=False)
def health() -> dict[str, str | bool]:
    return {"status": "ok", "version": poise.__version__, "speech": speech.is_available()}


@router.get("/api/pillars", tags=["catalogue"])
def list_pillars() -> list[dict[str, str]]:
    return PILLARS


@router.get("/api/roles", tags=["catalogue"])
def list_roles(service: Service) -> list[PublicRole]:
    return service.roles()


@router.get("/api/drills", tags=["catalogue"])
def list_drills(service: Service, pillar: Pillar | None = None) -> list[Drill]:
    return service.drills(pillar)


# --- sessions --------------------------------------------------------------------------------


@router.post("/api/session", tags=["session"], status_code=201)
def start_session(body: StartSession, service: Service) -> PublicSessionView:
    with _errors():
        return service.start(body.pillar, role_id=body.role_id, drill_id=body.drill_id)


@router.get("/api/session/{session_id}", tags=["session"])
def get_session(session_id: str, service: Service) -> PublicSessionView:
    with _errors():
        return service.view(session_id)


@router.post("/api/turn", tags=["session"])
def text_turn(body: TextTurn, service: Service) -> PublicSessionView:
    with _errors():
        return service.submit_text(body.session_id, body.text)


@router.post("/api/turn/audio", tags=["session"])
def audio_turn(
    session_id: Annotated[str, File()],
    audio: Annotated[UploadFile, File()],
    service: Service,
) -> PublicSessionView:
    if speech.on_zero_gpu():
        raise HTTPException(501, "On ZeroGPU, send voice through the web UI; the API takes text.")
    suffix = Path(audio.filename or "clip.wav").suffix or ".wav"
    with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as tmp:
        shutil.copyfileobj(audio.file, tmp)
    try:
        with _errors():
            return service.submit_audio(session_id, tmp.name)
    finally:
        Path(tmp.name).unlink(missing_ok=True)


@router.post("/api/debrief", tags=["session"])
def debrief(body: SessionRef, service: Service) -> SessionResult:
    with _errors():
        return service.finish(body.session_id)
