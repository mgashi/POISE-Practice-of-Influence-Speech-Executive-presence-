from __future__ import annotations

import poise


def test_package_has_version() -> None:
    assert poise.__version__
