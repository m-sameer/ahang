"""ScansionEngine port: normalize → read → match, for lines and poems."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import replace

from aruuz.core import (
    Lexicon,
    MeterCandidate,
    Normalizer,
    ScanResult,
    ScoringConfig,
    WordScanner,
)

from .matcher import FREE_COUNT, TrieMeterMatcher


class UrduScansionEngine:
    """Holds only its collaborators; every call is independent."""

    def __init__(
        self,
        normalizer: Normalizer,
        scanner: WordScanner,
        lexicon: Lexicon,
        matcher: TrieMeterMatcher,
    ) -> None:
        self._normalizer = normalizer
        self._scanner = scanner
        self._lexicon = lexicon
        self._matcher = matcher

    def scan(self, raw: str, config: ScoringConfig) -> ScanResult:
        line = self._normalizer.normalize(raw)
        return self._matcher.match(line, self._scanner.read(line, self._lexicon), config)

    def scan_lines(
        self, raw_lines: Sequence[str], config: ScoringConfig
    ) -> tuple[ScanResult, ...]:
        """Scan a poem; its dominant bahr leads every line that fits it."""
        lines = [self._normalizer.normalize(raw) for raw in raw_lines]
        readings = [self._scanner.read(line, self._lexicon) for line in lines]
        ranked = [
            self._matcher.rank(line, r, config) for line, r in zip(lines, readings, strict=True)
        ]
        bahr = _poem_dominant(ranked, config)
        if bahr is not None:
            for i, candidates in enumerate(ranked):
                if any(map(_is_exact, candidates)):
                    continue
                found = self._matcher.within_meter(lines[i], readings[i], bahr, config)
                if found is not None:
                    ranked[i] = [found, *candidates]
        return tuple(
            self._matcher.result(line, r, _lead_with(bahr, candidates), config)
            for line, r, candidates in zip(lines, readings, ranked, strict=True)
        )


def _is_exact(candidate: MeterCandidate) -> bool:
    return not candidate.divergences


def _poem_dominant(
    ranked: Sequence[Sequence[MeterCandidate]], config: ScoringConfig
) -> str | None:
    """The meter that fits most lines; ties go to the better-ranked one.

    A free-count meter fits nearly anything, so it leads only if no classical
    one fits the share of the scanned lines that the config asks for.
    """
    fits: dict[str, int] = defaultdict(int)
    ranks: dict[str, int] = defaultdict(int)
    free: set[str] = set()
    scanned = sum(any(map(_is_exact, candidates)) for candidates in ranked)
    for candidates in ranked:
        for candidate in filter(_is_exact, candidates):
            fits[candidate.meter.slug] += 1
            ranks[candidate.meter.slug] += candidate.rank
            if candidate.meter.category in FREE_COUNT:
                free.add(candidate.meter.slug)
    enough = config.poem_regular_share * scanned
    classical = [slug for slug, n in fits.items() if slug not in free and n >= enough]
    return min(classical or fits, key=lambda slug: (-fits[slug], ranks[slug]), default=None)


def _lead_with(bahr: str | None, candidates: Sequence[MeterCandidate]) -> list[MeterCandidate]:
    """Move ``bahr`` to the front where the line fits it exactly."""
    ordered = sorted(candidates, key=lambda c: not (c.meter.slug == bahr and _is_exact(c)))
    return [replace(c, rank=rank) for rank, c in enumerate(ordered, 1)]
