"""Application service: the one workflow shared by the Gradio UI and the HTTP API.

Everything returned from here is public data (``PublicSessionView``, ``SessionResult``).
Hidden role data stays inside ``Session`` objects in the ``SessionStore``.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable, Sequence
from typing import Any, Protocol

from pydantic import BaseModel

from poise.core.agents.engine import DrillEngine, NegotiationEngine
from poise.core.agents.loader import default_role_cards
from poise.core.agents.models import PublicRole, RoleCard
from poise.core.coach import Coach, CoachError, Debrief
from poise.core.config import Settings
from poise.core.drills import Drill, default_drills
from poise.core.llm import LLMClient
from poise.core.logging import get_logger, log_event
from poise.core.metrics import SpeechReport, report_for_turns, speaking_span
from poise.core.models import Pillar, Word
from poise.core.session import PublicSessionView, Session, SessionStore

logger = get_logger(__name__)

Transcriber = Callable[[str, "str | None"], list[Word]]


class SessionSink(Protocol):
    """Where finished sessions are persisted (see poise.core.storage)."""

    def save(self, record: dict[str, Any], audio_paths: Sequence[str] = ()) -> None: ...


class SessionResult(BaseModel):
    session: PublicSessionView
    report: SpeechReport | None = None
    debrief: Debrief | None = None
    coach_error: str | None = None


class HistoryEntry(BaseModel):
    session_id: str
    finished_at: float
    pillar: Pillar
    scenario: str
    turns: int
    wpm: float | None = None
    average_score: float | None = None


class PoiseService:
    def __init__(
        self,
        settings: Settings,
        llm: LLMClient,
        *,
        transcriber: Transcriber | None = None,
        store: SessionStore | None = None,
        sink: SessionSink | None = None,
        roles: dict[str, RoleCard] | None = None,
        drills: dict[str, Drill] | None = None,
        history_size: int = 50,
    ) -> None:
        self._settings = settings
        self._transcriber = transcriber
        self._store = store or SessionStore(ttl_s=settings.session_ttl_min * 60)
        self._sink = sink
        self._roles = roles if roles is not None else default_role_cards()
        self._drills = drills if drills is not None else default_drills()
        self._negotiation = NegotiationEngine(llm, temperature=settings.llm_temperature)
        self._drill_engine = DrillEngine()
        self._coach = Coach(llm, temperature=settings.llm_coach_temperature)
        self._history: deque[HistoryEntry] = deque(maxlen=history_size)
        self._audio: dict[str, list[str]] = {}

    # --- catalogue ---------------------------------------------------------------------------

    def roles(self) -> list[PublicRole]:
        return [card.public() for card in self._roles.values()]

    def drills(self, pillar: Pillar | None = None) -> list[Drill]:
        return [d for d in self._drills.values() if pillar is None or d.pillar == pillar]

    # --- lifecycle ---------------------------------------------------------------------------

    def start(
        self, pillar: Pillar, *, role_id: str | None = None, drill_id: str | None = None
    ) -> PublicSessionView:
        if pillar == Pillar.NEGOTIATION:
            card = self._role(role_id)
            session = self._store.create(pillar, role=card)
            self._negotiation.start(session)
            scenario = card.id
        else:
            drill = self._drill(drill_id, pillar)
            session = self._store.create(pillar, drill_id=drill.id)
            self._drill_engine.start(session, drill)
            scenario = drill.id
        log_event(
            logger, "session_started", session_id=session.id, pillar=pillar.value, scenario=scenario
        )
        return session.public_view()

    def submit_text(self, session_id: str, text: str) -> PublicSessionView:
        return self._submit(session_id, text.strip(), words=[], duration_s=0.0)

    def submit_audio(self, session_id: str, audio_path: str) -> PublicSessionView:
        if self._transcriber is None:
            raise RuntimeError("Speech input is not available on this server.")
        session = self._store.get(session_id)
        words = self._transcriber(audio_path, self._language(session))
        text = " ".join(w.text for w in words).strip()
        if self._settings.store_audio:
            self._audio.setdefault(session_id, []).append(audio_path)
        return self._submit(session_id, text, words=words, duration_s=speaking_span(words))

    def finish(self, session_id: str) -> SessionResult:
        session = self._store.get(session_id)
        session.finished = True
        language = self._language(session)
        has_audio = any(t.words for t in session.user_turns)
        report = report_for_turns(session.turns, language=language) if has_audio else None
        if report:
            session.metrics["speech"] = report.model_dump(exclude={"rolling_wpm"})

        debrief: Debrief | None = None
        coach_error: str | None = None
        if session.user_turns:
            try:
                debrief = self._coach.debrief(session, report, context=self._context(session))
            except CoachError as exc:
                coach_error = "The coach couldn't produce a debrief this time. Please try again."
                log_event(logger, "coach_failed", session_id=session.id, detail=str(exc)[:300])

        result = SessionResult(
            session=session.public_view(), report=report, debrief=debrief, coach_error=coach_error
        )
        self._record(session, result)
        self._store.delete(session_id)
        return result

    def view(self, session_id: str) -> PublicSessionView:
        return self._store.get(session_id).public_view()

    def history(self) -> list[HistoryEntry]:
        return list(reversed(self._history))

    # --- internals ---------------------------------------------------------------------------

    def _submit(
        self, session_id: str, text: str, *, words: list[Word], duration_s: float
    ) -> PublicSessionView:
        if not text:
            raise ValueError("Nothing to submit: say or type something first.")
        session = self._store.get(session_id)
        if session.finished:
            raise ValueError("This session is finished. Start a new one.")
        if session.pillar == Pillar.NEGOTIATION:
            self._negotiation.respond(session, text, words, duration_s)
        else:
            drill = self._drill(session.drill_id, session.pillar)
            self._drill_engine.respond(session, drill, text, words, duration_s)
        return session.public_view()

    def _record(self, session: Session, result: SessionResult) -> None:
        scenario = session.role.id if session.role else (session.drill_id or "")
        entry = HistoryEntry(
            session_id=session.id,
            finished_at=time.time(),
            pillar=session.pillar,
            scenario=scenario,
            turns=len(session.turns),
            wpm=result.report.wpm if result.report else None,
            average_score=result.debrief.average if result.debrief else None,
        )
        self._history.append(entry)
        if self._sink is not None:
            record = {
                **entry.model_dump(mode="json"),
                "role_version": session.role.version if session.role else None,
                "result": result.model_dump(mode="json"),
            }
            try:
                self._sink.save(record, audio_paths=self._audio.pop(session.id, []))
            except Exception:  # storage must never break the user's session
                log_event(logger, "storage_failed", session_id=session.id)
        log_event(
            logger,
            "session_finished",
            session_id=session.id,
            pillar=session.pillar.value,
            scenario=scenario,
            turns=len(session.turns),
            average_score=entry.average_score,
        )

    def _role(self, role_id: str | None) -> RoleCard:
        if role_id not in self._roles:
            raise ValueError(f"Unknown role: {role_id!r}")
        return self._roles[role_id]

    def _drill(self, drill_id: str | None, pillar: Pillar) -> Drill:
        drill = self._drills.get(drill_id or "")
        if drill is None or drill.pillar != pillar:
            raise ValueError(f"Unknown drill for {pillar.value}: {drill_id!r}")
        return drill

    def _language(self, session: Session) -> str:
        if session.role:
            return session.role.language
        drill = self._drills.get(session.drill_id or "")
        return drill.language if drill else "en"

    def _context(self, session: Session) -> str:
        if session.role:
            public = session.role.public()
            return f"Negotiation. {public.briefing} User's goal: {public.user_goal}"
        drill = self._drills.get(session.drill_id or "")
        return f"{drill.title}. {drill.instructions}" if drill else ""
