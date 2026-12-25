"""The user's rulings on single lines, held against the engine.

``tests/golden/rulings.jsonl`` has one line a row: its text, the meter it is in, and
where the user ruled on a word, the weights that word may have.  A row marked
``failing`` is one the engine does not read as ruled yet.  The mark comes off, by
hand, when a change mends the line; a test sees to it that it is neither early nor
late.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from aruuz.adapters.bootstrap import Services
from aruuz.core import WEIGHT_FLEX, legacy_glyph_to_weight


@dataclass(frozen=True)
class Ruling:
    id: str
    text: str
    meter: str
    words: tuple[tuple[str, tuple[str, ...]], ...]  # a word and what it may weigh
    failing: bool


def load_rulings(path: Path) -> tuple[Ruling, ...]:
    rows = [json.loads(row) for row in path.read_text(encoding="utf-8").splitlines() if row]
    return tuple(
        Ruling(
            row["id"],
            row["text"],
            row["meter"],
            tuple((w["word"], tuple(w["weights"])) for w in row.get("words", ())),
            row.get("failing", False),
        )
        for row in rows
    )


def _agrees(weights: Sequence[int], code: str) -> bool:
    ruled = [legacy_glyph_to_weight(glyph) for glyph in code]
    return len(ruled) == len(weights) and all(
        a == b or WEIGHT_FLEX in (a, b) for a, b in zip(ruled, weights, strict=True)
    )


def is_held(services: Services, ruling: Ruling) -> bool:
    """Whether the line scans in its meter with the ruled words as ruled."""
    review = services.islah([ruling.text], ruling.meter, False).lines[0]
    best = review.result.dominant
    if not review.fits or best is None:
        return False
    surfaces = [word.surface for word in review.result.line.words]
    return all(
        word in surfaces
        and any(_agrees(best.word_weights[surfaces.index(word)], code) for code in codes)
        for word, codes in ruling.words
    )


def evaluate_rulings(services: Services, rulings: Sequence[Ruling]) -> dict[str, Any]:
    held = [ruling.id for ruling in rulings if is_held(services, ruling)]
    total = len(rulings)
    return {
        "held": {"ok": len(held), "total": total, "pct": 100 * len(held) / total if total else 0.0},
        "not_held": sorted({r.id for r in rulings} - set(held)),
    }
