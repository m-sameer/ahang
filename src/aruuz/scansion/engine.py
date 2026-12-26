"""ScansionEngine port: normalize → read → match, for lines and poems."""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import replace

from aruuz.core import (
    Lexicon,
    Meter,
    MeterCandidate,
    NormalizedLine,
    Normalizer,
    ScanResult,
    ScoringConfig,
    WordReading,
    WordScanner,
)

from .matcher import FREE_COUNT, TrieMeterMatcher
from .taqti import meter_family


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
        """A line alone is a poem of one line: where it fits several classical
        meters, the canonical one leads here too."""
        return self.scan_lines((raw,), config)[0]

    def scan_lines(self, raw_lines: Sequence[str], config: ScoringConfig) -> tuple[ScanResult, ...]:
        """Scan a poem; its dominant bahr leads every line that fits it."""
        lines = [self._normalizer.normalize(raw) for raw in raw_lines]
        readings = [self._scanner.read(line, self._lexicon) for line in lines]
        ranked = [
            self._matcher.rank(line, r, config) for line, r in zip(lines, readings, strict=True)
        ]
        bahr = _poem_dominant(ranked, config, self._matcher.canonical)
        bahr = self._loose_meter(bahr, lines, readings, ranked, config) or bahr
        if bahr is not None:
            for i, candidates in enumerate(ranked):
                if _is_settled(candidates, bahr):
                    continue
                found = self._matcher.within_meter(lines[i], readings[i], bahr, config)
                if found is not None:
                    ranked[i] = [found, *candidates]
                elif not any(map(_is_exact, candidates)):
                    ranked[i] = self._held_against(bahr, lines[i], readings[i], candidates, config)
        departures = [
            self._matcher.nearest_in(line, r, bahr, config)
            if bahr is not None and _is_elsewhere(candidates, bahr, self._matcher.family)
            else None
            for line, r, candidates in zip(lines, readings, ranked, strict=True)
        ]
        ranked = [_lead_with(bahr, candidates) for candidates in ranked]
        fits = Counter(c.meter.slug for each in ranked for c in filter(_is_exact, each))
        return tuple(
            replace(
                self._matcher.result(line, r, each, config),
                rivals=_rivals(each, fits),
                departure=departure,
            )
            for line, r, each, departure in zip(lines, readings, ranked, departures, strict=True)
        )

    def _loose_meter(
        self,
        bahr: str | None,
        lines: Sequence[NormalizedLine],
        readings: Sequence[tuple[WordReading, ...]],
        ranked: list[list[MeterCandidate]],
        config: ScoringConfig,
    ) -> str | None:
        """A meter that only a poem can claim, if more of its lines fit that than fit
        ``bahr``; its lines are then ranked in it.  A classical ``bahr`` stands as long
        as it fits the share of the lines that :func:`_poem_dominant` asks for."""
        held = sum(any(c.meter.slug == bahr for c in filter(_is_exact, r)) for r in ranked)
        enough = config.poem_regular_share * len(lines)
        classical = bahr is not None and not self._matcher.is_free_count(bahr)
        if len(lines) < 2 or (classical and held >= enough):
            return None
        for slug, target in self._matcher.only_for_poems.items():
            found = [
                self._matcher.fit(line, r, target, config)
                for line, r in zip(lines, readings, strict=True)
            ]
            count = sum(each is not None for each in found)
            if count > held and count >= enough:
                for i, each in enumerate(found):
                    if each is not None:
                        ranked[i] = [each, *filter(_is_exact, ranked[i])]
                return slug
        return None

    def _held_against(
        self,
        bahr: str,
        line: NormalizedLine,
        readings: tuple[WordReading, ...],
        candidates: Sequence[MeterCandidate],
        config: ScoringConfig,
    ) -> list[MeterCandidate]:
        """The nearest meters of a line that fits none, the poem's own before all:
        where it breaks is where it leaves that."""
        near = self._matcher.nearest_in(line, readings, bahr, config)
        if near is None:
            return list(candidates)
        return [near, *(c for c in candidates if c.meter.slug != near.meter.slug)]


def _rivals(candidates: Sequence[MeterCandidate], fits: Mapping[str, int]) -> tuple[Meter, ...]:
    """The classical meters that have as good a claim to a line as its first one.

    ``fits`` is how many lines of the poem each meter fits.  Two names for the same
    weights are no rivals, nor are two patterns of the rubai.
    """
    exact = [c for c in candidates if _is_exact(c)]
    if not exact:
        return ()
    best, *others = exact
    return tuple(
        c.meter
        for c in others
        if c.meter.category not in FREE_COUNT
        and fits[c.meter.slug] >= fits[best.meter.slug]
        and meter_family(c.meter) != meter_family(best.meter)
        and c.word_weights != best.word_weights
    )


def _is_exact(candidate: MeterCandidate) -> bool:
    return not candidate.divergences


def _is_elsewhere(
    candidates: Sequence[MeterCandidate], bahr: str, family: Callable[[str], str]
) -> bool:
    """Whether a line has a meter, but not the poem's."""
    exact = {family(c.meter.slug) for c in filter(_is_exact, candidates)}
    return bool(exact) and family(bahr) not in exact


def _is_settled(candidates: Sequence[MeterCandidate], bahr: str) -> bool:
    """Whether a line needs no rare reading: it is in the poem's meter, or in a
    classical one, since a poem may change its meter.  That it fits a free-count
    meter says little."""
    return any(
        c.meter.slug == bahr or c.meter.category not in FREE_COUNT
        for c in filter(_is_exact, candidates)
    )


def _poem_dominant(
    ranked: Sequence[Sequence[MeterCandidate]],
    config: ScoringConfig,
    canonical: Collection[str] = (),
) -> str | None:
    """The meter that fits most lines.  Of classical meters that fit as many, a
    canonical one leads; other ties go to the better-ranked meter.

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
    best = min(classical or fits, key=lambda slug: (-fits[slug], ranks[slug]), default=None)
    if best is None or best in free:
        return best
    tied = [slug for slug, n in fits.items() if n == fits[best] and slug not in free]
    priors = config.meter_priors  # what a caller asks for goes before what is usual
    return min(tied, key=lambda s: (-priors.get(s, 0.0), s not in canonical, ranks[s]))


def _lead_with(bahr: str | None, candidates: Sequence[MeterCandidate]) -> list[MeterCandidate]:
    """Move ``bahr`` to the front where the line fits it exactly."""
    ordered = sorted(candidates, key=lambda c: not (c.meter.slug == bahr and _is_exact(c)))
    return [replace(c, rank=rank) for rank, c in enumerate(ordered, 1)]
