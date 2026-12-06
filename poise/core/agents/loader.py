"""Load and validate role cards from YAML. Invalid cards fail fast with file-level errors."""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import ValidationError

from poise.core.agents.models import RoleCard

ROLES_DIR = Path(__file__).resolve().parent / "roles"


class RoleCardError(ValueError):
    """One or more role cards are invalid."""


def load_role_card(path: Path) -> RoleCard:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise RoleCardError(f"{path.name}: invalid YAML: {exc}") from exc
    if not isinstance(data, dict):
        raise RoleCardError(f"{path.name}: expected a mapping at the top level")
    try:
        card = RoleCard.model_validate(data)
    except ValidationError as exc:
        details = "; ".join(
            f"{'.'.join(str(p) for p in err['loc'])}: {err['msg']}" for err in exc.errors()
        )
        raise RoleCardError(f"{path.name}: {details}") from exc
    if card.id != path.stem:
        raise RoleCardError(f"{path.name}: id {card.id!r} must match the file name")
    return card


def load_role_cards(directory: Path = ROLES_DIR) -> dict[str, RoleCard]:
    errors: list[str] = []
    cards: dict[str, RoleCard] = {}
    for path in sorted(directory.glob("*.yaml")):
        try:
            card = load_role_card(path)
        except RoleCardError as exc:
            errors.append(str(exc))
            continue
        cards[card.id] = card
    if errors:
        raise RoleCardError("Invalid role cards:\n" + "\n".join(errors))
    if not cards:
        raise RoleCardError(f"No role cards found in {directory}")
    return cards


@lru_cache
def default_role_cards() -> dict[str, RoleCard]:
    return load_role_cards()
