"""Composition root: the only place where concrete adapters are wired to services."""

from dataclasses import dataclass

from poise.config.settings import Settings


@dataclass(frozen=True, slots=True)
class Container:
    settings: Settings
    # Adapters and application services are added here as they are implemented,
    # e.g. llm: LLMProvider, session_service: SessionService.


def build_container(settings: Settings) -> Container:
    return Container(settings=settings)
