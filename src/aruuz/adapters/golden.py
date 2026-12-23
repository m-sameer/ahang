"""The golden dataset (``pritchett.jsonl``): what each engine makes of it.

Every line of the set comes with the meter its ghazal has, so here, unlike in
``analysis``, a reading is simply right or wrong.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import groupby
from pathlib import Path
from threading import Event, Thread
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict

from aruuz.core import Meter

from .bootstrap import Services
from .legacy import chosen_meters, read_rows
from .poems import broken_words


class Outcome(StrEnum):
    RIGHT = "durust"
    WRONG = "ghalat"
    NONE = "bebahr"


@dataclass(frozen=True)
class GoldenLine:
    poet: str
    ghazal: str
    number: int  # 1-based, within the ghazal
    text: str
    expected: tuple[Meter, ...]
    in_baseline: bool = False  # legacy read exactly this text
    legacy: tuple[Meter, ...] = ()  # and this is what it said
    restored: str | None = None  # as it should read, where the text is wrong


@dataclass(frozen=True)
class GoldenRecord:
    line: GoldenLine
    current: Meter | None  # read alone
    offered: bool  # the right meter is among the candidates
    right_in_ghazal: bool  # read with the rest of the ghazal
    broken: tuple[str, ...]  # words at which the nearest meter breaks

    @property
    def outcome(self) -> Outcome:
        if self.current is None:
            return Outcome.NONE
        return Outcome.RIGHT if self.current in self.line.expected else Outcome.WRONG


@dataclass(frozen=True)
class MeterFigures:
    meter: Meter
    lines: int
    right: int
    right_in_ghazal: int


@dataclass(frozen=True)
class GoldenFigures:
    lines: int
    ghazals: int
    outcomes: dict[Outcome, int]
    offered: int
    right_in_ghazal: int
    both_lines: int  # lines that legacy has read too
    both_current: int
    both_legacy: int
    meters: list[MeterFigures]  # commonest first
    confusions: list[tuple[Meter, Meter, int]]  # expected, given, lines
    broken_words: list[tuple[str, int]]

    @property
    def right(self) -> int:
        return self.outcomes[Outcome.RIGHT]


class _Corruption(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    line: str  # key in the set
    text: str
    restored: str
    note: str


class _Corruptions(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    corruptions: tuple[_Corruption, ...]


def _restored(path: Path | None, rows: Sequence[dict[str, Any]]) -> dict[str, str]:
    """Key and right text of each line that is known to be wrong."""
    if path is None or not rows or not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    known = _Corruptions.model_validate(data).corruptions
    texts = {row["key"]: row["raw"] for row in rows}
    for each in known:
        if texts.get(each.line) != each.text:
            raise ValueError(f"{path.name}: {each.line} does not read {each.text!r}")
    return {each.line: each.restored for each in known}


def load_golden(
    path: Path,
    services: Services,
    baseline: Path | None = None,
    corruptions: Path | None = None,
) -> tuple[GoldenLine, ...]:
    """The set in its own order; no lines if the file is missing.  ``corruptions``
    lists lines whose text is wrong: they are marked, not changed."""
    rows = list(read_rows(path))
    restored = _restored(corruptions, rows)
    wanted = {row["raw"] for row in rows}
    legacy = {
        row["raw"]: chosen_meters(row, services)
        for row in (read_rows(baseline) if baseline and rows else ())
        if row["raw"] in wanted
    }
    counts: Counter[str] = Counter()
    lines: list[GoldenLine] = []
    for row in rows:
        place = row["key"].split(".")[0]
        poet, ghazal = place.split("|")
        counts[place] += 1
        ident, text = row["expected_meter_id"], row["raw"]
        expected = (
            services.legacy_meters(row["expected_meter"])
            if ident is None
            else services.registry.by_legacy_id(ident)
        )
        if not expected:
            raise ValueError(f"{row['key']}: no meter is called {row['expected_meter']!r}")
        lines.append(
            GoldenLine(
                poet,
                ghazal,
                counts[place],
                text,
                expected,
                text in legacy,
                legacy.get(text, ()),
                restored.get(row["key"]),
            )
        )
    return tuple(lines)


def score(services: Services, lines: Sequence[GoldenLine]) -> Iterator[list[GoldenRecord]]:
    """The records of one ghazal after another."""
    for _, group in groupby(lines, key=lambda line: (line.poet, line.ghazal)):
        ghazal = list(group)
        together = services.engine.scan_lines([x.text for x in ghazal], services.config)
        records: list[GoldenRecord] = []
        for line, whole in zip(ghazal, together, strict=True):
            alone = services.engine.scan(line.text, services.config)
            best, best_whole = alone.dominant, whole.dominant
            records.append(
                GoldenRecord(
                    line=line,
                    current=best.meter if best else None,
                    offered=best is not None
                    and any(c.meter in line.expected for c in alone.candidates),
                    right_in_ghazal=best_whole is not None and best_whole.meter in line.expected,
                    broken=broken_words(alone),
                )
            )
        yield records


def summarise(records: Sequence[GoldenRecord]) -> GoldenFigures:
    outcomes = Counter(r.outcome for r in records)
    by_meter: dict[str, list[GoldenRecord]] = defaultdict(list)
    names: dict[str, Meter] = {}
    confusions: Counter[tuple[str, str]] = Counter()
    for r in records:
        expected = r.line.expected[0]
        names[expected.slug] = expected
        by_meter[expected.slug].append(r)
        if r.current is not None and r.outcome is Outcome.WRONG:
            names[r.current.slug] = r.current
            confusions[expected.slug, r.current.slug] += 1
    both = [r for r in records if r.line.in_baseline]
    return GoldenFigures(
        lines=len(records),
        ghazals=len({(r.line.poet, r.line.ghazal) for r in records}),
        outcomes={kind: outcomes[kind] for kind in Outcome},
        offered=sum(r.offered for r in records),
        right_in_ghazal=sum(r.right_in_ghazal for r in records),
        both_lines=len(both),
        both_current=sum(r.outcome is Outcome.RIGHT for r in both),
        both_legacy=sum(any(m in r.line.expected for m in r.line.legacy) for r in both),
        meters=[
            MeterFigures(
                names[slug],
                len(part),
                sum(r.outcome is Outcome.RIGHT for r in part),
                sum(r.right_in_ghazal for r in part),
            )
            for slug, part in sorted(by_meter.items(), key=lambda m: -len(m[1]))
        ],
        confusions=[(names[a], names[b], n) for (a, b), n in confusions.most_common()],
        broken_words=Counter(w for r in records for w in r.broken).most_common(),
    )


class GoldenReport:
    """Scores the set once, in the background; ``records`` is ``None`` until then."""

    def __init__(self, services: Services, lines: Sequence[GoldenLine]) -> None:
        self._services = services
        self._lines = lines
        self._stop = Event()
        self._thread = Thread(target=self._run, name="golden-report", daemon=True)
        self.records: list[GoldenRecord] | None = None

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join()

    def _run(self) -> None:
        done: list[GoldenRecord] = []
        for ghazal in score(self._services, self._lines):
            if self._stop.is_set():
                return
            done += ghazal
        self.records = done
