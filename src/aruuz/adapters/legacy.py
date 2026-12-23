"""What the legacy engine said, read from the files in ``tests/golden``."""

from __future__ import annotations

import json
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aruuz.core import Meter

from .bootstrap import Services
from .corpus import Corpus

_NO_MATCH = "No meter match found"


@dataclass(frozen=True)
class LegacyLine:
    name: str | None  # the meter it chose
    names: tuple[str, ...]  # every meter it offered
    ms: float


@dataclass(frozen=True)
class Verified:
    """How many of the hand-verified lines each engine gets right."""

    lines: int
    current: int
    legacy: int


def read_rows(path: Path) -> Iterator[dict[str, Any]]:
    if path.is_file():
        with path.open(encoding="utf-8") as lines:
            yield from (json.loads(line) for line in lines if line.strip())


def _legacy_line(row: dict[str, Any]) -> LegacyLine:
    names = [c["meter_name"] for c in row["candidates"] if c["meter_name"] != _NO_MATCH]
    name = row["dominant"]
    return LegacyLine(None if name == _NO_MATCH else name, tuple(names), row["ms"])


def chosen_meters(row: Mapping[str, Any], services: Services) -> tuple[Meter, ...]:
    """The meters that legacy's answer to a baseline row stands for today."""
    name = _legacy_line(dict(row)).name
    return services.legacy_meters(name) if name else ()


def load_legacy(path: Path, corpus: Corpus) -> dict[str, tuple[LegacyLine, ...]]:
    """Legacy's answer for every line of each book, in the order of the book.

    A book is left out unless the baseline has exactly the same text.
    """
    texts: dict[str, list[str]] = {b.slug: [] for b in corpus.books}
    found: dict[str, list[LegacyLine]] = {b.slug: [] for b in corpus.books}
    for row in read_rows(path):
        slug = (row["source"].get("corpus_id") or "").rsplit("-", 1)[-1]
        if slug in found:
            texts[slug].append(row["raw"])
            found[slug].append(_legacy_line(row))
    return {
        book.slug: tuple(found[book.slug])
        for book in corpus.books
        if texts[book.slug] == [line for poem in book.poems for line in poem.lines]
    }


def check_verified(folder: Path, services: Services) -> Verified | None:
    """Score both engines on ``verified.jsonl``; ``None`` if the files are missing."""
    truth = [r for r in read_rows(folder / "verified.jsonl") if r["status"] == "verified"]
    keys = {r["key"] for r in truth}
    baseline: Mapping[str, dict[str, Any]] = {
        r["key"]: r for r in read_rows(folder / "baseline.jsonl") if r["key"] in keys
    }
    if not truth or len(baseline) < len(keys):
        return None
    current = legacy = 0
    for entry in truth:
        ident, name = entry["expected_meter_id"], entry["expected_meter"]
        right = (
            services.legacy_meters(name)
            if ident is None
            else services.registry.by_legacy_id(ident)
        )
        best = services.engine.scan(entry["raw"], services.config).dominant
        current += best is not None and best.meter in right
        chosen = next(c for c in baseline[entry["key"]]["candidates"] if c["is_default"])
        legacy += chosen["meter_name"] == name if ident is None else chosen["meter_id"] == ident
    return Verified(len(truth), current, legacy)
