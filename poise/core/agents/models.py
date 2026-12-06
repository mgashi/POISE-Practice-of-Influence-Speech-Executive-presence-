"""Role card schema. Cards are versioned YAML files validated on load.

Fields under "hidden" (``hidden_goals``, ``walk_away_limits``, ``tactics``, ``escalation``) are
marked ``exclude=True``: they are used to build the agent prompt on the server, but
``model_dump()`` / JSON serialisation never includes them. Use ``RoleCard.public()`` for
anything that leaves the server.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SLUG = r"^[a-z][a-z0-9_]*$"
SEMVER = r"^\d+\.\d+\.\d+$"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Persona(_Strict):
    summary: str = Field(min_length=10, description="One line, shown to the user")
    style: list[str] = Field(min_length=1, description="How the agent talks (prompt only)")
    opening_line: str = Field(min_length=1)


class WalkAwayLimit(_Strict):
    name: str = Field(pattern=SLUG)
    value: float
    unit: str
    description: str


class EscalationStep(_Strict):
    level: int = Field(ge=1)
    trigger: str
    behaviour: str
    pushback: bool = True


class PublicRole(_Strict):
    """Everything about a role that the browser may see."""

    id: str
    version: str
    name: str
    title: str
    language: str
    summary: str
    briefing: str
    user_goal: str


class RoleCard(_Strict):
    schema_version: Literal[1] = 1
    id: str = Field(pattern=SLUG)
    version: str = Field(pattern=SEMVER)
    name: str = Field(min_length=1)
    title: str = Field(min_length=1)
    language: Literal["en", "de"] = "en"
    briefing: str = Field(min_length=20, description="Scenario shown to the user")
    user_goal: str = Field(min_length=10, description="What the user is trying to achieve")
    persona: Persona

    # Hidden: server-side only, never serialised.
    hidden_goals: list[str] = Field(min_length=1, exclude=True, repr=False)
    walk_away_limits: list[WalkAwayLimit] = Field(min_length=1, exclude=True, repr=False)
    tactics: list[str] = Field(min_length=1, exclude=True, repr=False)
    escalation: list[EscalationStep] = Field(min_length=1, exclude=True, repr=False)

    @field_validator("escalation")
    @classmethod
    def _levels_ascending_and_unique(cls, steps: list[EscalationStep]) -> list[EscalationStep]:
        levels = [s.level for s in steps]
        if levels != sorted(set(levels)):
            raise ValueError("escalation levels must be unique and ascending")
        return steps

    @model_validator(mode="after")
    def _unique_limit_names(self) -> RoleCard:
        names = [lim.name for lim in self.walk_away_limits]
        if len(names) != len(set(names)):
            raise ValueError("walk_away_limits names must be unique")
        return self

    def public(self) -> PublicRole:
        return PublicRole(
            id=self.id,
            version=self.version,
            name=self.name,
            title=self.title,
            language=self.language,
            summary=self.persona.summary,
            briefing=self.briefing,
            user_goal=self.user_goal,
        )
