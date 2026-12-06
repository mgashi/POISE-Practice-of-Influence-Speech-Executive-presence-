"""Small shared value types used across core modules."""

from __future__ import annotations

from enum import Enum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Pillar(str, Enum):
    NEGOTIATION = "negotiation"
    CALM = "calm"
    LEADER = "leader"


class Word(BaseModel):
    """One recognised word with timestamps in seconds from the start of its clip."""

    model_config = ConfigDict(frozen=True)

    text: str
    start: float = Field(ge=0)
    end: float = Field(ge=0)

    @model_validator(mode="after")
    def _end_after_start(self) -> Word:
        if self.end < self.start:
            raise ValueError("end must be >= start")
        return self


Speaker = Literal["user", "agent"]


class Turn(BaseModel):
    """One utterance in a session. ``offset`` places it on the session timeline (seconds)."""

    speaker: Speaker
    text: str
    offset: float = Field(default=0.0, ge=0)
    words: list[Word] = Field(default_factory=list)
    pushback: bool = False
    latency_ms: int | None = None
