"""Adapters stay thin: only bootstrap may import the engine package."""

from __future__ import annotations

import ast
from pathlib import Path

ADAPTERS = Path(__file__).resolve().parents[2] / "src" / "aruuz" / "adapters"


def test_only_bootstrap_imports_the_engine() -> None:
    files = list(ADAPTERS.rglob("*.py"))
    assert files
    offenders = {
        path.name
        for path in files
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        for name in (
            [node.module or ""]
            if isinstance(node, ast.ImportFrom)
            else [a.name for a in node.names]
            if isinstance(node, ast.Import)
            else []
        )
        if name.startswith(("aruuz.scansion", "aruuz.rhyme"))
    }
    assert offenders == {"bootstrap.py"}
