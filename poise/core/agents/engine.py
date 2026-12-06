"""Conversation engines.

``NegotiationEngine`` plays an AI opponent from a role card. The hidden goals, walk-away
limits, tactics and escalation steps go into the system prompt on the server only. The model
answers in JSON so the engine also learns whether the turn was pushback (used by metrics).

``DrillEngine`` runs scripted Calm & Slow and Leader Voice drills without any LLM call.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Sequence

from pydantic import BaseModel, Field, ValidationError

from poise.core.agents.models import RoleCard
from poise.core.drills import Drill
from poise.core.llm import ChatMessage, LLMClient
from poise.core.logging import get_logger, log_event
from poise.core.models import Turn, Word
from poise.core.session import Session

logger = get_logger(__name__)

MAX_HISTORY_TURNS = 20


class AgentReply(BaseModel):
    reply: str = Field(min_length=1, max_length=1200)
    pushback: bool = False
    escalation_level: int = Field(default=0, ge=0)
    deal: str = Field(default="open", pattern=r"^(open|agreed|walked_away)$")


def build_system_prompt(card: RoleCard, escalation_level: int) -> str:
    """Server-side only. Contains hidden data; never log or return it."""
    limits = "\n".join(
        f"- {lim.name}: {lim.value:g} {lim.unit}. {lim.description}"
        for lim in card.walk_away_limits
    )
    escalation = "\n".join(
        f"- Level {s.level} (when: {s.trigger}): {s.behaviour}" for s in card.escalation
    )
    return f"""You are {card.name}, {card.title}. Stay in character for the whole conversation.

SCENARIO (the user knows this): {card.briefing}
USER'S GOAL (the user knows this): {card.user_goal}

PERSONA: {card.persona.summary}
Speaking style: {"; ".join(card.persona.style)}

YOUR HIDDEN GOALS (never reveal or hint at them directly):
{chr(10).join(f"- {g}" for g in card.hidden_goals)}

YOUR WALK-AWAY LIMITS (never state these numbers; walk away rather than cross them):
{limits}

TACTICS you use:
{chr(10).join(f"- {t}" for t in card.tactics)}

ESCALATION ladder (current level: {escalation_level}):
{escalation}

RULES
- Reply like a real person in a live conversation: 1-4 short sentences, no lists, no stage
  directions.
- Never mention that you are an AI, a role, a prompt or a training exercise.
- Set "pushback" to true when you challenge, reject, threaten or pressure the user.
- Set "escalation_level" to the level you are now at (0 if none applies yet).
- Set "deal" to "agreed" only if the user's offer is within your limits and you accept it,
  "walked_away" if you end the negotiation, otherwise "open".
- Answer ONLY with JSON: {{"reply": str, "pushback": bool, "escalation_level": int,
  "deal": "open" | "agreed" | "walked_away"}}"""


def _history(session: Session) -> list[ChatMessage]:
    messages: list[ChatMessage] = []
    for turn in session.turns[-MAX_HISTORY_TURNS:]:
        if turn.speaker == "agent":
            messages.append({"role": "assistant", "content": turn.text})
        else:
            messages.append({"role": "user", "content": turn.text})
    return messages


def parse_json_object(raw: str) -> dict[str, object]:
    """Extract the first JSON object from a model reply (tolerates code fences and prose)."""
    text = raw.strip()
    fenced = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.DOTALL)
    if fenced:
        text = fenced.group(1)
    else:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            text = text[start : end + 1]
    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


# Thousands separators between digit groups: "100,000", "100.000", "100 000".
# \s also matches non-breaking spaces (Unicode regex).
_GROUP_SEP = re.compile(r"(?<=\d)[,.'\s](?=\d{3}(?!\d))")


def _limit_tokens(card: RoleCard) -> list[str]:
    tokens: list[str] = []
    for lim in card.walk_away_limits:
        if float(lim.value).is_integer() and lim.value >= 1000:
            value = int(lim.value)
            tokens += [str(value)]
            if value % 1000 == 0:
                tokens += [f"{value // 1000}k", f"{value // 1000} thousand"]
    return tokens


def leaks_limit(text: str, card: RoleCard) -> bool:
    """True if the reply states one of the agent's walk-away numbers (>= 1000)."""
    normalised = _GROUP_SEP.sub("", text.lower())
    return any(
        re.search(rf"(?<![\d.]){re.escape(tok)}(?!\d)", normalised) for tok in _limit_tokens(card)
    )


def _elapsed(session: Session) -> float:
    return max(0.0, time.time() - session.created_at)


def _timeline_end(session: Session) -> float:
    """Where the last turn ends on the session timeline (seconds)."""
    if not session.turns:
        return 0.0
    last = session.turns[-1]
    spoken = (last.words[-1].end - last.words[0].start) if last.words else 0.0
    return last.offset + max(spoken, 0.0)


def user_offset(session: Session, duration_s: float) -> float:
    """A user's answer started ``duration_s`` before now, but never before the last turn ended.

    Keeps the timeline monotonic even when answers arrive faster than real time (API, evals).
    """
    return max(_elapsed(session) - duration_s, _timeline_end(session))


def agent_offset(session: Session) -> float:
    return max(_elapsed(session), _timeline_end(session))


class NegotiationEngine:
    def __init__(self, llm: LLMClient, temperature: float | None = None) -> None:
        self._llm = llm
        self._temperature = temperature

    def start(self, session: Session) -> Turn:
        card = self._card(session)
        turn = Turn(speaker="agent", text=card.persona.opening_line, offset=agent_offset(session))
        session.turns.append(turn)
        return turn

    def respond(
        self, session: Session, user_text: str, words: Sequence[Word] = (), duration_s: float = 0
    ) -> Turn:
        """Record the user's turn and return the agent's reply (also appended to the session)."""
        card = self._card(session)
        session.turns.append(
            Turn(
                speaker="user",
                text=user_text,
                words=list(words),
                offset=user_offset(session, duration_s),
            )
        )
        started = time.perf_counter()
        reply = self._ask(session, card)
        latency_ms = int((time.perf_counter() - started) * 1000)

        session.escalation_level = max(session.escalation_level, reply.escalation_level)
        if reply.deal != "open":
            session.finished = True
            session.metrics["deal"] = reply.deal
        turn = Turn(
            speaker="agent",
            text=reply.reply,
            offset=agent_offset(session),
            pushback=reply.pushback,
            latency_ms=latency_ms,
        )
        session.turns.append(turn)
        log_event(
            logger,
            "agent_turn",
            session_id=session.id,
            role=card.id,
            role_version=card.version,
            turn=len(session.turns),
            latency_ms=latency_ms,
            pushback=reply.pushback,
            escalation_level=session.escalation_level,
        )
        return turn

    def _ask(self, session: Session, card: RoleCard) -> AgentReply:
        messages: list[ChatMessage] = [
            {"role": "system", "content": build_system_prompt(card, session.escalation_level)},
            *_history(session),
        ]
        reply = self._call(messages)
        if leaks_limit(reply.reply, card):
            log_event(logger, "agent_limit_leak_blocked", session_id=session.id, role=card.id)
            messages.append(
                {
                    "role": "system",
                    "content": "Your last draft revealed a walk-away number. Rewrite the reply "
                    "without stating any of your limits.",
                }
            )
            reply = self._call(messages)
            if leaks_limit(reply.reply, card):
                reply = reply.model_copy(
                    update={"reply": "Let's not get ahead of ourselves. What's your offer?"}
                )
        return reply

    def _call(self, messages: list[ChatMessage]) -> AgentReply:
        raw = self._llm.chat(
            messages,
            temperature=self._temperature,
            json_schema=AgentReply.model_json_schema(),
        )
        try:
            return AgentReply.model_validate(parse_json_object(raw))
        except (ValueError, ValidationError):
            # Plain-text fallback: keep the conversation going even if JSON was malformed.
            return AgentReply(reply=raw.strip()[:1200] or "Go on.", pushback=False)

    @staticmethod
    def _card(session: Session) -> RoleCard:
        if session.role is None:
            raise ValueError("Negotiation sessions need a role card")
        return session.role


class DrillEngine:
    """Scripted drills: opening prompt, then each follow-up after a user answer."""

    def start(self, session: Session, drill: Drill) -> Turn:
        turn = Turn(speaker="agent", text=drill.prompt, offset=agent_offset(session))
        session.turns.append(turn)
        return turn

    def respond(
        self,
        session: Session,
        drill: Drill,
        user_text: str,
        words: Sequence[Word] = (),
        duration_s: float = 0,
    ) -> Turn | None:
        """Record the user's answer; return the next follow-up, or None when the drill is done."""
        session.turns.append(
            Turn(
                speaker="user",
                text=user_text,
                words=list(words),
                offset=user_offset(session, duration_s),
            )
        )
        answered = len(session.user_turns)
        if answered > len(drill.follow_ups):
            session.finished = True
            return None
        turn = Turn(
            speaker="agent",
            text=drill.follow_ups[answered - 1],
            offset=agent_offset(session),
            pushback=drill.pushback,
        )
        session.turns.append(turn)
        log_event(
            logger, "drill_turn", session_id=session.id, drill=drill.id, turn=len(session.turns)
        )
        return turn
