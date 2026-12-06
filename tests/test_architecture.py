"""poise.core must stay framework-free so it can run behind any UI or API."""

from __future__ import annotations

import ast
from pathlib import Path

CORE = Path(__file__).resolve().parent.parent / "poise" / "core"
FORBIDDEN = {"gradio", "fastapi", "starlette", "uvicorn"}


def _imported_roots(path: Path) -> set[str]:
    roots: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            roots |= {alias.name.split(".")[0] for alias in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            roots.add(node.module.split(".")[0])
    return roots


def test_core_has_no_framework_imports() -> None:
    offenders = {
        str(p.relative_to(CORE)): sorted(_imported_roots(p) & FORBIDDEN)
        for p in CORE.rglob("*.py")
        if _imported_roots(p) & FORBIDDEN
    }
    assert offenders == {}
