"""Scans the whole corpus once, in the background, for the pages about it."""

from __future__ import annotations

import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from threading import Event, Thread

from aruuz.core import Meter

from .analysis import LineRecord
from .bootstrap import Services, meter_family
from .corpus import Book, Corpus, Poem
from .legacy import LegacyLine
from .poems import broken_words, scan_poem


class Problem(StrEnum):
    UNMATCHED = "bebahr"  # no meter fits the line
    DIFFERS = "mukhtalif"  # the line has a meter, but not the poem's


@dataclass(frozen=True)
class ProblemLine:
    kind: Problem
    poem: Poem
    number: int  # 1-based, within the poem
    text: str
    meter: Meter | None  # the line's own


@dataclass(frozen=True)
class PoemReport:
    meter: Meter | None
    problems: tuple[ProblemLine, ...]
    records: tuple[LineRecord, ...]

    def count(self, kind: Problem) -> int:
        return sum(p.kind is kind for p in self.problems)


@dataclass(frozen=True)
class BookReport:
    poems: dict[str, PoemReport]
    records: tuple[LineRecord, ...]

    @property
    def lines(self) -> int:
        return len(self.records)

    def problems(self, kind: Problem) -> list[ProblemLine]:
        return [p for poem in self.poems.values() for p in poem.problems if p.kind is kind]


_NOTHING = LegacyLine(None, (), 0.0)


def report_poem(
    services: Services, book: str, poem: Poem, legacy: Sequence[LegacyLine]
) -> PoemReport:
    scanned = scan_poem(services, poem.lines)
    problems: list[ProblemLine] = []
    records: list[LineRecord] = []
    for number, (text, result, followed, old) in enumerate(
        zip(poem.lines, scanned.results, scanned.followed, legacy, strict=True), 1
    ):
        own = result.dominant.meter if result.dominant else None
        if not followed and result.line.words:
            kind = Problem.DIFFERS if own else Problem.UNMATCHED
            problems.append(ProblemLine(kind, poem, number, text, own))
        records.append(_record(services, book, poem, number, own, old))
    return PoemReport(scanned.meter, tuple(problems), tuple(records))


def _record(
    services: Services, book: str, poem: Poem, number: int, in_poem: Meter | None, old: LegacyLine
) -> LineRecord:
    text = poem.lines[number - 1]
    start = time.perf_counter()
    alone = services.engine.scan(text, services.config)
    ms = (time.perf_counter() - start) * 1000
    exact = [c for c in alone.candidates if not c.divergences]
    # Names that legacy kept apart may be one meter today; count them once.
    offered = {meter_family(m) for name in old.names for m in services.legacy_meters(name)[:1]}
    return LineRecord(
        book=book,
        poem=poem,
        number=number,
        text=text,
        current=alone.dominant.meter if alone.dominant else None,
        current_fits=len(exact),
        in_poem=in_poem,
        legacy=services.legacy_meters(old.name) if old.name else (),
        legacy_name=old.name,
        legacy_fits=len(offered),
        licenses=tuple(used.kind for used in alone.licenses),
        broken=broken_words(alone),
        ms=ms,
        legacy_ms=old.ms,
    )


class CorpusReports:
    """A book's report is ``None`` until its scan is done."""

    def __init__(
        self, services: Services, corpus: Corpus, legacy: Mapping[str, Sequence[LegacyLine]]
    ) -> None:
        self._services = services
        self._corpus = corpus
        self._legacy = legacy
        self._done: dict[str, BookReport] = {}
        self._stop = Event()
        self._thread = Thread(target=self._run, name="corpus-reports", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join()

    def get(self, slug: str) -> BookReport | None:
        return self._done.get(slug)

    def _run(self) -> None:
        for book in self._corpus.books:
            report = self._report(book)
            if report is None:
                return
            self._done[book.slug] = report

    def _report(self, book: Book) -> BookReport | None:
        count = sum(len(p.lines) for p in book.poems)
        legacy = self._legacy.get(book.slug, (_NOTHING,) * count)
        poems: dict[str, PoemReport] = {}
        at = 0
        for poem in book.poems:
            if self._stop.is_set():
                return None
            old = legacy[at : at + len(poem.lines)]
            poems[poem.id] = report_poem(self._services, book.slug, poem, old)
            at += len(poem.lines)
        return BookReport(poems, tuple(r for p in poems.values() for r in p.records))
