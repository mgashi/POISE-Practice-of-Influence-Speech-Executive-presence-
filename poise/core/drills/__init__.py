"""Scripted drills for Calm & Slow and Leader Voice (YAML, validated on load)."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from poise.core.models import Pillar

DRILLS_DIR = Path(__file__).resolve().parent


class DrillError(ValueError):
    """A drill file is invalid."""


class Drill(BaseModel):
    """A drill: an opening prompt, then scripted follow-ups (pushback or hostile questions)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^[a-z][a-z0-9_]*$")
    version: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    pillar: Pillar
    title: str
    language: str = "en"
    instructions: str = Field(min_length=10, description="Shown before the user starts")
    prompt: str = Field(min_length=5, description="The first line the user responds to")
    follow_ups: list[str] = Field(default_factory=list)
    pushback: bool = Field(default=True, description="Follow-ups count as pushback for metrics")
    time_limit_s: int | None = Field(default=None, gt=0)


def load_drills(directory: Path = DRILLS_DIR) -> dict[str, Drill]:
    drills: dict[str, Drill] = {}
    errors: list[str] = []
    for path in sorted(directory.glob("*.yaml")):
        try:
            drill = Drill.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        except (yaml.YAMLError, ValidationError) as exc:
            errors.append(f"{path.name}: {exc}")
            continue
        if drill.id != path.stem:
            errors.append(f"{path.name}: id {drill.id!r} must match the file name")
            continue
        drills[drill.id] = drill
    if errors:
        raise DrillError("Invalid drills:\n" + "\n".join(errors))
    return drills


@lru_cache
def default_drills() -> dict[str, Drill]:
    return load_drills()


def drills_for(pillar: Pillar) -> list[Drill]:
    return [d for d in default_drills().values() if d.pillar == pillar]
