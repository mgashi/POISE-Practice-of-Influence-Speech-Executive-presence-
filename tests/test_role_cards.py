from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from poise.core.agents.loader import ROLES_DIR, RoleCardError, load_role_card, load_role_cards
from poise.core.agents.models import RoleCard

HIDDEN = ("hidden_goals", "walk_away_limits", "tactics", "escalation")


def _valid_card() -> dict[str, object]:
    return yaml.safe_load((ROLES_DIR / "hard_bargainer.yaml").read_text())


def _write(tmp_path: Path, data: dict[str, object], name: str = "hard_bargainer") -> Path:
    path = tmp_path / f"{name}.yaml"
    path.write_text(yaml.safe_dump(data))
    return path


def test_all_shipped_cards_are_valid() -> None:
    cards = load_role_cards()
    assert {"hard_bargainer", "bluffer", "staller", "impatient_executive"} <= set(cards)
    for card in cards.values():
        assert card.version.count(".") == 2


@pytest.mark.parametrize("field", HIDDEN)
def test_hidden_fields_are_required(tmp_path: Path, field: str) -> None:
    data = _valid_card()
    del data[field]
    with pytest.raises(RoleCardError, match=field):
        load_role_card(_write(tmp_path, data))


def test_unknown_field_is_rejected(tmp_path: Path) -> None:
    data = _valid_card()
    data["secret_sauce"] = "x"
    with pytest.raises(RoleCardError, match="secret_sauce"):
        load_role_card(_write(tmp_path, data))


def test_version_must_be_semver(tmp_path: Path) -> None:
    data = _valid_card()
    data["version"] = "v1"
    with pytest.raises(RoleCardError, match="version"):
        load_role_card(_write(tmp_path, data))


def test_id_must_match_file_name(tmp_path: Path) -> None:
    with pytest.raises(RoleCardError, match="must match the file name"):
        load_role_card(_write(tmp_path, _valid_card(), name="other_name"))


def test_escalation_levels_must_ascend(tmp_path: Path) -> None:
    data = _valid_card()
    steps = data["escalation"]
    assert isinstance(steps, list)
    data["escalation"] = list(reversed(steps))
    with pytest.raises(RoleCardError, match="ascending"):
        load_role_card(_write(tmp_path, data))


def test_invalid_yaml_reports_file(tmp_path: Path) -> None:
    path = tmp_path / "broken.yaml"
    path.write_text("id: [unclosed")
    with pytest.raises(RoleCardError, match=r"broken\.yaml"):
        load_role_card(path)


def test_loader_collects_all_errors(tmp_path: Path) -> None:
    (tmp_path / "a.yaml").write_text("- not a mapping")
    (tmp_path / "b.yaml").write_text("id: [unclosed")
    with pytest.raises(RoleCardError) as exc:
        load_role_cards(tmp_path)
    assert "a.yaml" in str(exc.value) and "b.yaml" in str(exc.value)


def test_hidden_fields_never_serialised() -> None:
    card = RoleCard.model_validate(_valid_card())
    dumped = card.model_dump_json() + repr(card) + card.public().model_dump_json()
    for field in HIDDEN:
        assert field not in dumped
    assert "100000" not in dumped  # max_price walk-away limit
