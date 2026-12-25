"""Scan results arranged for the templates.  Layout only; no prosody."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from aruuz.core import (
    LicenseKind,
    Meter,
    MeterCandidate,
    MeterCategory,
    NormalizedLine,
    ScanResult,
)

from ..poems import PoemScan
from ..serialize import Terms
from . import labels
from .qafiya_view import QafiyaView
from .taqti import Mark, Piece, Taqti, broken, pieces, raw_word, taqti


@dataclass(frozen=True)
class LineView:
    number: int
    pieces: tuple[Piece, ...]  # the raw line, cut where words are marked
    has_words: bool
    follows: bool
    meter: Meter | None
    taqti: Taqti | None  # in the line's meter, or else in the nearest
    licenses: tuple[LicenseKind, ...]
    rivals: tuple[Meter, ...]  # they fit as well: the meter shown is a choice
    others: tuple[Meter, ...]
    nearest: tuple[Meter, ...]
    breaks: tuple[str, ...]  # where one change would mend it, if there are several places
    departure: Taqti | None  # in the poem's meter, if the line is in another
    departs_from: Meter | None
    split: str  # the word that runs over the middle of the line, if any


@dataclass(frozen=True)
class FootView:
    name: str
    weights: tuple[int, ...]
    zihafat: tuple[str, ...]


def poem_view(
    scanned: PoemScan, terms: Terms, rhyme: QafiyaView | None = None
) -> list[LineView]:
    marks = rhyme.marks if rhyme else ((),) * len(scanned.results)
    lines = zip(scanned.results, scanned.followed, marks, strict=True)
    return [line_view(n, *line, terms) for n, line in enumerate(lines, 1)]


def line_view(
    number: int, result: ScanResult, follows: bool, marks: Sequence[Mark], terms: Terms
) -> LineView:
    line, candidates, best = result.line, result.candidates, result.dominant
    first = candidates[0] if candidates else None
    split = terms.split_word(best) if best else None
    gone = result.departure or (None if best else first)
    return LineView(
        number=number,
        pieces=pieces(line.raw, (*broken(line, first), *marks)),
        has_words=bool(line.words),
        follows=follows,
        meter=best.meter if best else None,
        taqti=taqti(line, first, terms) if first else None,
        licenses=tuple(used.kind for used in best.licenses) if best else (),
        rivals=result.rivals,
        others=tuple(c.meter for c in candidates[1:] if c.meter not in result.rivals)
        if best
        else (),
        nearest=() if best else tuple(c.meter for c in candidates),
        breaks=_places(line, gone) if gone else (),
        departure=taqti(line, result.departure, terms) if result.departure else None,
        departs_from=result.departure.meter if result.departure else None,
        split=raw_word(line.raw, line.words[split]) if split is not None else "",
    )


def _places(line: NormalizedLine, near: MeterCandidate) -> tuple[str, ...]:
    if len(near.breaks) < 2:
        return ()  # it is marked in the taqti
    words = [raw_word(line.raw, word) for word in line.words]
    return tuple(
        labels.break_at(
            words[place.first : place.first + place.words],
            words[place.first] if place.first < len(words) else None,
        )
        for place in near.breaks
    )


def feet_view(meter: Meter, terms: Terms) -> list[FootView]:
    """The feet of a meter, each with the zihafat that made it."""
    changes: dict[int, list[str]] = {}
    for step in meter.lineage:
        if place := re.match(r"foot (\d+)", step.description):
            changes.setdefault(int(place[1]), []).append(terms.zihaf_names[step.zihafat])
    return [
        FootView(terms.rukn_names[name], terms.rukn_weights[name], tuple(changes.get(i, ())))
        for i, name in enumerate(meter.feet, 1)
    ]


@dataclass(frozen=True)
class MeterGroup:
    id: str
    title: str
    meters: tuple[Meter, ...]


def meter_groups(meters: Iterable[Meter]) -> list[MeterGroup]:
    """The meters by bahr, as their names begin; those that are not regular by kind."""
    groups: dict[str, list[Meter]] = {}
    for meter in meters:
        regular = meter.category is MeterCategory.REGULAR
        title = meter.name_urdu.split()[0] if regular else labels.CATEGORIES[meter.category]
        groups.setdefault(title, []).append(meter)
    return [
        MeterGroup(f"bahr-{number}", title, tuple(found))
        for number, (title, found) in enumerate(groups.items(), 1)
    ]
