"""Silent coach: transcript + speech metrics -> structured ``Debrief``.

The coach never sees the opponent's hidden goals or limits, so nothing in a debrief can leak
them. The LLM is asked for JSON matching ``Debrief``; the reply is validated with Pydantic and,
on failure, retried once with the validation error. Evidence quotes that do not appear in the
user's own words are dropped rather than shown.
"""

from __future__ import annotations

import json
import re

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    computed_field,
    field_validator,
)

from poise.core.agents.engine import parse_json_object
from poise.core.llm import ChatMessage, LLMClient, LLMError
from poise.core.logging import get_logger, log_event
from poise.core.metrics import SpeechReport
from poise.core.models import Pillar
from poise.core.session import Session

logger = get_logger(__name__)

DIMENSIONS: dict[Pillar, tuple[str, ...]] = {
    Pillar.NEGOTIATION: ("outcome", "composure", "assertiveness", "clarity"),
    Pillar.CALM: ("pace", "pauses", "fillers", "composure_under_pushback"),
    Pillar.LEADER: ("clarity", "decisiveness", "brevity", "sentence_endings"),
}


class CoachError(RuntimeError):
    """The coach could not produce a valid debrief."""


class DimensionScore(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dimension: str
    score: int = Field(ge=1, le=5)
    evidence: list[str] = Field(default_factory=list, max_length=3)
    comment: str = Field(default="", max_length=400)


class Debrief(BaseModel):
    model_config = ConfigDict(extra="forbid")

    summary: str = Field(min_length=1, max_length=600)
    scores: list[DimensionScore] = Field(min_length=1)
    improvements: list[str] = Field(min_length=3, max_length=3)

    @field_validator("improvements")
    @classmethod
    def _non_empty(cls, items: list[str]) -> list[str]:
        if any(not item.strip() for item in items):
            raise ValueError("improvements must not be empty")
        return items

    @computed_field  # type: ignore[prop-decorator]
    @property
    def average(self) -> float:
        return round(sum(s.score for s in self.scores) / len(self.scores), 2)


def _contains_quote(haystack: str, quote: str) -> bool:
    words = re.sub(r"[^\w\s]", " ", quote.lower()).split()
    if not words:
        return False
    target = " ".join(words)
    source = " ".join(re.sub(r"[^\w\s]", " ", haystack.lower()).split())
    return target in source


def build_messages(
    session: Session, report: SpeechReport | None, context: str
) -> list[ChatMessage]:
    dims = DIMENSIONS[session.pillar]
    transcript = "\n".join(
        f"{'USER' if t.speaker == 'user' else 'COUNTERPART'}: {t.text}" for t in session.turns
    )
    metrics = report.model_dump(exclude={"rolling_wpm"}) if report else {}
    system = (
        "You are an expert executive communication coach. You observed a practice session "
        "silently and now give an honest, specific debrief to the USER.\n"
        f"Score exactly these dimensions from 1 (poor) to 5 (excellent): {', '.join(dims)}.\n"
        "For each, quote up to 3 short phrases the USER actually said as evidence (copy them "
        "verbatim from the transcript). Give exactly 3 concrete, actionable improvements. "
        "Use the speech metrics for pace, pauses and fillers; typical calm pace is 130-160 "
        "words per minute.\n"
        'Answer ONLY with JSON: {"summary": str, "scores": [{"dimension": str, '
        '"score": 1-5, "evidence": [str], "comment": str}], "improvements": [str, str, str]}'
    )
    user = (
        f"PILLAR: {session.pillar.value}\nCONTEXT: {context}\n\nTRANSCRIPT:\n{transcript}\n\n"
        f"SPEECH METRICS (user only):\n{json.dumps(metrics, ensure_ascii=False)}"
    )
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


class Coach:
    def __init__(self, llm: LLMClient, temperature: float = 0.2) -> None:
        self._llm = llm
        self._temperature = temperature

    def debrief(
        self, session: Session, report: SpeechReport | None = None, context: str = ""
    ) -> Debrief:
        messages = build_messages(session, report, context)
        expected = set(DIMENSIONS[session.pillar])
        last_error = ""
        for attempt in range(2):  # first try + one retry on parse/validation failure
            try:
                raw = self._llm.chat(
                    messages,
                    temperature=self._temperature,
                    json_schema=Debrief.model_json_schema(),
                )
            except LLMError as exc:
                raise CoachError("The coach is unavailable right now.") from exc
            try:
                debrief = Debrief.model_validate(parse_json_object(raw))
                missing = expected - {s.dimension for s in debrief.scores}
                if missing:
                    raise ValueError(f"missing dimensions: {sorted(missing)}")
            except (ValueError, ValidationError) as exc:
                last_error = str(exc)[:500]
                log_event(logger, "coach_parse_failed", session_id=session.id, attempt=attempt + 1)
                messages = [
                    *messages,
                    {"role": "assistant", "content": raw[:4000]},
                    {
                        "role": "user",
                        "content": f"That was not valid. Error: {last_error}\n"
                        "Reply again with ONLY the corrected JSON object.",
                    },
                ]
                continue
            return self._clean(debrief, session, expected)
        raise CoachError(f"Coach returned invalid output twice: {last_error}")

    @staticmethod
    def _clean(debrief: Debrief, session: Session, expected: set[str]) -> Debrief:
        """Keep only expected dimensions and evidence the user really said."""
        said = " ".join(t.text for t in session.user_turns)
        scores = [
            s.model_copy(update={"evidence": [q for q in s.evidence if _contains_quote(said, q)]})
            for s in debrief.scores
            if s.dimension in expected
        ]
        return debrief.model_copy(update={"scores": scores})
