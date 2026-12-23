"""Scan a poem and say which lines keep to its meter."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from aruuz.core import Meter, ScanResult

from .bootstrap import Services, follows, poem_meter


@dataclass(frozen=True)
class PoemScan:
    results: tuple[ScanResult, ...]
    meter: Meter | None
    followed: tuple[bool, ...]  # per line


def broken_words(result: ScanResult) -> tuple[str, ...]:
    """The words at which the nearest meter breaks; none if a meter fits."""
    if not result.candidates or any(not c.divergences for c in result.candidates):
        return ()
    at = {d.word_index for d in result.candidates[0].divergences if d.word_index >= 0}
    return tuple(result.line.words[i].surface for i in sorted(at))


def scan_poem(services: Services, lines: Sequence[str]) -> PoemScan:
    results = services.engine.scan_lines(lines, services.config)
    meter = poem_meter(results)
    return PoemScan(
        results, meter, tuple(meter is not None and follows(r, meter) for r in results)
    )
