"""Holds a poem against one meter, and offers repairs for the lines that leave it.

A repair is offered only if the line then scans in that meter.  Whether it still
says what the poet means is for the poet to judge.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from aruuz.core import (
    Lexicon,
    Meter,
    MeterCandidate,
    NormalizedLine,
    Normalizer,
    ScanResult,
    ScansionEngine,
    ScoringConfig,
    WordReading,
    WordScanner,
)
from aruuz.scansion.matcher import FREE_COUNT, Target, TrieMeterMatcher
from aruuz.scansion.registry import YamlMeterRegistry
from aruuz.scansion.taqti import meter_family, poem_meter

from .data import IslahData
from .repairs import RepairKind, repairs

__all__ = ["IslahEngine", "LineReview", "RepairKind", "Review", "Suggestion"]


@dataclass(frozen=True)
class Suggestion:
    """One repaired line.  ``before`` and ``after`` are as in :class:`.Repair`."""

    kind: RepairKind
    before: str
    after: str
    result: ScanResult  # the new line in the meter

    @property
    def text(self) -> str:
        return self.result.line.raw


@dataclass(frozen=True)
class LineReview:
    """``result`` holds the line against the meter aimed at, if there is one."""

    fits: bool
    result: ScanResult
    suggestions: tuple[Suggestion, ...] = ()


@dataclass(frozen=True)
class Review:
    meter: Meter | None  # None: no line has a meter and the poet named none
    repairable: bool  # whether repairs mean anything in this meter
    lines: tuple[LineReview, ...]


class IslahEngine:
    """Holds only its collaborators; every call is independent."""

    def __init__(
        self,
        normalizer: Normalizer,
        scanner: WordScanner,
        lexicon: Lexicon,
        matcher: TrieMeterMatcher,
        registry: YamlMeterRegistry,
        scansion: ScansionEngine,
        data: IslahData,
    ) -> None:
        self._normalizer = normalizer
        self._scanner = scanner
        self._lexicon = lexicon
        self._matcher = matcher
        self._registry = registry
        self._scansion = scansion
        self._data = data

    def review(
        self, raw_lines: Sequence[str], config: ScoringConfig, slug: str | None = None
    ) -> Review:
        """Review a poem in the meter ``slug``, or in the one most lines have.

        Raises ``KeyError`` for a slug that names no meter.
        """
        named = self._registry.by_slug(slug) if slug is not None else None
        scanned = self._scansion.scan_lines(raw_lines, config) if named is None else ()
        meter = named or poem_meter(scanned)
        if meter is None:
            return Review(None, False, tuple(LineReview(False, r) for r in scanned))
        repairable = meter.category not in FREE_COUNT
        family = meter_family(meter)
        target = self._matcher.target(
            m.slug for m in self._registry.meters() if meter_family(m) == family
        )
        return Review(
            meter,
            repairable,
            tuple(self._line(raw, meter, target, repairable, config) for raw in raw_lines),
        )

    def _line(
        self, raw: str, meter: Meter, target: Target, repairable: bool, config: ScoringConfig
    ) -> LineReview:
        line, readings = self._read(raw)
        fit = self._matcher.fit(line, readings, target, config)
        if fit is not None:
            return LineReview(True, _result(line, readings, fit))
        if not readings:
            return LineReview(False, _result(line, readings, None))
        # An izafat that is not written, or a rare reading: the line stands, but
        # it is worth saying where the izafat belongs.
        rare = self._matcher.within_meter(line, readings, meter.slug, config)
        near = self._matcher.nearest(line, readings, target, config)
        # A line too far from the meter for a nearest one is past a single repair.
        search = repairable and near is not None
        found = self._suggestions(raw, target, config) if search else iter(())
        if rare is not None:
            written = [s for s in found if s.kind is RepairKind.IZAFAT]
            return LineReview(
                True, _result(line, readings, rare), tuple(written[: self._data.most])
            )
        return LineReview(
            False,
            _result(line, readings, near),
            tuple(s for _, s in zip(range(self._data.most), found, strict=False)),
        )

    def _suggestions(
        self, raw: str, target: Target, config: ScoringConfig
    ) -> Iterator[Suggestion]:
        order = list(RepairKind)
        seen = {raw}
        ranked = sorted(
            repairs(raw, self._lexicon, self._data), key=lambda r: (order.index(r.kind), r.size)
        )
        for repair in ranked:
            if repair.text in seen:
                continue
            seen.add(repair.text)
            line, readings = self._read(repair.text)
            fit = self._matcher.fit(line, readings, target, config)
            if fit is not None:
                result = _result(line, readings, fit)
                yield Suggestion(repair.kind, repair.before, repair.after, result)

    def _read(self, raw: str) -> tuple[NormalizedLine, tuple[WordReading, ...]]:
        line = self._normalizer.normalize(raw)
        return line, self._scanner.read(line, self._lexicon)


def _result(
    line: NormalizedLine, readings: tuple[WordReading, ...], found: MeterCandidate | None
) -> ScanResult:
    exact = found is not None and not found.divergences
    return ScanResult(
        line=line,
        readings=readings,
        dominant=found if exact else None,
        candidates=(found,) if found is not None else (),
    )
