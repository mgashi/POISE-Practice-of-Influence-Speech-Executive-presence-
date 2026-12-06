"""Server-side session state.

The browser and UI state only ever hold a session ID and a ``PublicSessionView``. The full
``Session`` (with the role card's hidden goals and walk-away limits) lives in ``SessionStore``
on the server and is never serialised with those fields: ``role`` is excluded from dumps.
"""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from poise.core.agents.models import PublicRole, RoleCard
from poise.core.models import Pillar, Turn


class SessionNotFoundError(KeyError):
    """Unknown or expired session ID."""


class PublicSessionView(BaseModel):
    """The only session representation that may leave the server."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str
    pillar: Pillar
    role: PublicRole | None = None
    drill_id: str | None = None
    turns: list[Turn]
    metrics: dict[str, Any] = Field(default_factory=dict)
    finished: bool = False


class Session(BaseModel):
    model_config = ConfigDict(arbitrary_types_allowed=True)

    id: str = Field(default_factory=lambda: secrets.token_urlsafe(16))
    pillar: Pillar
    role: RoleCard | None = Field(default=None, exclude=True, repr=False)
    drill_id: str | None = None
    created_at: float = Field(default_factory=time.time)
    last_active: float = Field(default_factory=time.time)
    turns: list[Turn] = Field(default_factory=list)
    escalation_level: int = 0
    metrics: dict[str, Any] = Field(default_factory=dict)
    finished: bool = False

    @property
    def user_turns(self) -> list[Turn]:
        return [t for t in self.turns if t.speaker == "user"]

    def public_view(self) -> PublicSessionView:
        return PublicSessionView(
            id=self.id,
            pillar=self.pillar,
            role=self.role.public() if self.role else None,
            drill_id=self.drill_id,
            turns=list(self.turns),
            metrics=dict(self.metrics),
            finished=self.finished,
        )


class SessionStore:
    """Thread-safe in-memory store with idle expiry. Swap for Redis when running >1 process."""

    def __init__(self, ttl_s: float = 3600, clock: Callable[[], float] = time.time) -> None:
        self._ttl_s = ttl_s
        self._clock = clock
        self._lock = threading.Lock()
        self._sessions: dict[str, Session] = {}

    def create(
        self, pillar: Pillar, *, role: RoleCard | None = None, drill_id: str | None = None
    ) -> Session:
        now = self._clock()
        session = Session(
            pillar=pillar, role=role, drill_id=drill_id, created_at=now, last_active=now
        )
        with self._lock:
            self._purge_expired_locked(now)
            self._sessions[session.id] = session
        return session

    def get(self, session_id: str) -> Session:
        now = self._clock()
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None or now - session.last_active > self._ttl_s:
                self._sessions.pop(session_id, None)
                raise SessionNotFoundError(session_id)
            session.last_active = now
            return session

    def delete(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def __len__(self) -> int:
        with self._lock:
            return len(self._sessions)

    def _purge_expired_locked(self, now: float) -> None:
        expired = [k for k, s in self._sessions.items() if now - s.last_active > self._ttl_s]
        for key in expired:
            del self._sessions[key]
