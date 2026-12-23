"""Shared fixtures: golden rows and the assembled engine."""

from __future__ import annotations

import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _rows(name: str) -> Iterator[dict[str, Any]]:
    with (ROOT / "tests" / "golden" / name).open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)


@pytest.fixture(scope="session")
def baseline() -> list[dict[str, Any]]:
    return list(_rows("baseline.jsonl"))


@pytest.fixture(scope="session")
def golden() -> list[dict[str, Any]]:
    return list(_rows("verified.jsonl"))
