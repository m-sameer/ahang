"""Statistics over the corpus, and the current engine beside the legacy one.

Both engines are compared on lines read alone, because that is how the legacy
baseline was made.  Finding a meter does not make it the right one, so besides
coverage there are measures that need no answer key: how far the lines of a
poem agree with each other, and which engine sides with the poem where the two
differ.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from statistics import median

from aruuz.core import LicenseKind, Meter, MeterCategory

from .bootstrap import meter_family
from .corpus import Poem


class Agreement(StrEnum):
    SAME = "ek"
    DIFFERENT = "mukhtalif"
    ONLY_CURRENT = "sirf-naya"
    ONLY_LEGACY = "sirf-purana"
    NEITHER = "koi-nahin"


@dataclass(frozen=True)
class LineRecord:
    """One line of the corpus as each engine reads it."""

    book: str
    poem: Poem
    number: int  # 1-based, within the poem
    text: str
    current: Meter | None  # read alone
    current_fits: int
    in_poem: Meter | None  # read with the rest of the poem
    legacy: tuple[Meter, ...]  # the meters legacy's name stands for today
    legacy_name: str | None
    legacy_fits: int
    licenses: tuple[LicenseKind, ...]
    broken: tuple[str, ...]  # words at which the nearest meter breaks
    ms: float
    legacy_ms: float

    @property
    def agreement(self) -> Agreement:
        if self.current is None:
            return Agreement.ONLY_LEGACY if self.legacy else Agreement.NEITHER
        if not self.legacy:
            return Agreement.ONLY_CURRENT
        same = meter_family(self.current) in map(meter_family, self.legacy)
        return Agreement.SAME if same else Agreement.DIFFERENT


@dataclass(frozen=True)
class EngineFigures:
    found: int
    consistent: int  # lines in the meter most of their poem has
    single: int  # lines that fit exactly one meter
    flexible: int  # lines given to bahr-e-hindi or bahr-e-zamzama
    median_ms: float


@dataclass(frozen=True)
class Verdict:
    """Lines the engines read differently in poems whose meter both agree on."""

    current: int = 0
    legacy: int = 0
    neither: int = 0

    @property
    def lines(self) -> int:
        return self.current + self.legacy + self.neither


@dataclass(frozen=True)
class SectionFigures:
    heading: str
    lines: int
    current: int
    legacy: int


@dataclass(frozen=True)
class Analysis:
    lines: int
    current: EngineFigures
    legacy: EngineFigures
    agreement: dict[Agreement, int]
    verdict: Verdict
    changed_by_poem: int  # lines whose meter changes when the poem is read whole
    consistent_in_poem: int
    poems: dict[str, int]  # per book
    meters: list[tuple[Meter, dict[str, int]]]  # poems per book, commonest first
    licenses: list[tuple[LicenseKind, int]]
    sections: list[SectionFigures]
    broken_words: list[tuple[str, int]]


_FLEXIBLE = (MeterCategory.HINDI, MeterCategory.ZAMZAMA)
_Reading = Callable[[LineRecord], Meter | None]


def _by_legacy(line: LineRecord) -> Meter | None:
    return line.legacy[0] if line.legacy else None


def _majority(lines: Iterable[LineRecord], reading: _Reading) -> Meter | None:
    found = [m for line in lines if (m := reading(line)) is not None]
    if not found:
        return None
    family, _ = Counter(map(meter_family, found)).most_common(1)[0]
    return next(m for m in found if meter_family(m) == family)


def _in(meter: Meter | None, poem: Meter | None) -> bool:
    return meter is not None and poem is not None and meter_family(meter) == meter_family(poem)


@dataclass
class _PoemTotals:
    """Sums over the poems, each judged by its own majority."""

    consistent: Counter[str] = field(default_factory=Counter)
    verdict: Counter[str] = field(default_factory=Counter)
    poems: Counter[str] = field(default_factory=Counter)
    names: dict[str, Meter] = field(default_factory=dict)
    meters: dict[str, Counter[str]] = field(default_factory=lambda: defaultdict(Counter))

    def add(self, lines: Sequence[LineRecord]) -> None:
        book = lines[0].book
        self.poems[book] += 1
        readings: dict[str, _Reading] = {
            "current": lambda r: r.current,
            "legacy": _by_legacy,
            "in_poem": lambda r: r.in_poem,
        }
        poem = {name: _majority(lines, reading) for name, reading in readings.items()}
        for name, reading in readings.items():
            self.consistent[name] += sum(_in(reading(r), poem[name]) for r in lines)
        whole = poem["in_poem"]
        if whole is not None:
            family = meter_family(whole)
            self.names.setdefault(family, whole)
            self.meters[family][book] += 1
        if _in(poem["current"], poem["legacy"]):
            for r in lines:
                if r.agreement is Agreement.DIFFERENT:
                    self.verdict[
                        "current"
                        if _in(r.current, poem["current"])
                        else "legacy"
                        if _in(_by_legacy(r), poem["legacy"])
                        else "neither"
                    ] += 1


def _figures(
    readings: Sequence[Meter | None], fits: Sequence[int], ms: Sequence[float], consistent: int
) -> EngineFigures:
    return EngineFigures(
        found=sum(m is not None for m in readings),
        consistent=consistent,
        single=sum(n == 1 for n in fits),
        flexible=sum(m is not None and m.category in _FLEXIBLE for m in readings),
        median_ms=median(ms) if ms else 0.0,
    )


def analyse(lines: Sequence[LineRecord]) -> Analysis:
    by_poem: dict[tuple[str, str], list[LineRecord]] = defaultdict(list)
    by_section: dict[str, list[LineRecord]] = defaultdict(list)
    for line in lines:
        by_poem[line.book, line.poem.id].append(line)
        by_section[line.poem.heading].append(line)
    totals = _PoemTotals()
    for poem in by_poem.values():
        totals.add(poem)
    kinds = Counter(line.agreement for line in lines)
    return Analysis(
        lines=len(lines),
        current=_figures(
            [r.current for r in lines],
            [r.current_fits for r in lines],
            [r.ms for r in lines],
            totals.consistent["current"],
        ),
        legacy=_figures(
            [_by_legacy(r) for r in lines],
            [r.legacy_fits for r in lines],
            [r.legacy_ms for r in lines],
            totals.consistent["legacy"],
        ),
        agreement={kind: kinds[kind] for kind in Agreement},
        verdict=Verdict(**totals.verdict),
        changed_by_poem=sum(r.current != r.in_poem for r in lines),
        consistent_in_poem=totals.consistent["in_poem"],
        poems=dict(totals.poems),
        meters=[
            (totals.names[family], dict(books))
            for family, books in sorted(totals.meters.items(), key=lambda m: -m[1].total())
        ],
        licenses=Counter(kind for r in lines for kind in r.licenses).most_common(),
        sections=[
            SectionFigures(
                heading,
                len(part),
                sum(r.current is not None for r in part),
                sum(bool(r.legacy) for r in part),
            )
            for heading, part in by_section.items()
        ],
        broken_words=Counter(word for r in lines for word in r.broken).most_common(),
    )
