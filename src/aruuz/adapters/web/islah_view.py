"""An islah arranged for the templates.  Layout only; no prosody.

Each line is a table of two rows of weights over the same columns, the line's
own and the meter's, so that a difference is a column where they disagree.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass, replace

from aruuz.core import DivergenceKind, Meter, MeterCandidate

from ..bootstrap import LineReview, Review
from ..serialize import Terms
from .view import Cell, raw_word, word_cells


@dataclass(frozen=True)
class Column:
    taqti: int | None  # None: the line has no syllable here
    wazn: int | None  # None: the meter has no syllable here
    foot: int

    @property
    def differs(self) -> bool:
        return self.taqti != self.wazn


@dataclass(frozen=True)
class Comparison:
    words: tuple[Cell, ...]
    columns: tuple[Column, ...]
    feet: tuple[Cell, ...]

    @property
    def differs(self) -> bool:
        return any(column.differs for column in self.columns)


@dataclass(frozen=True)
class IslahLine:
    number: int
    text: str
    fits: bool
    izafats: tuple[str, ...]  # words that fit only if read with an izafat
    comparison: Comparison | None  # None: the line has no Urdu words


@dataclass(frozen=True)
class IslahView:
    meter: Meter | None
    is_nearest: bool
    is_free: bool
    lines: tuple[IslahLine, ...]


def islah_view(review: Review, terms: Terms) -> IslahView:
    return IslahView(
        review.meter,
        review.is_nearest,
        review.meter is not None and not review.repairable,
        tuple(line_of(number, each, terms) for number, each in enumerate(review.lines, 1)),
    )


def line_of(number: int, each: LineReview, terms: Terms) -> IslahLine:
    line, candidates = each.result.line, each.result.candidates
    return IslahLine(
        number,
        line.raw,
        each.fits,
        tuple(raw_word(line.raw, line.words[i]) for i in each.unwritten),
        _comparison(each, candidates[0], terms) if candidates else None,
    )


def _comparison(each: LineReview, candidate: MeterCandidate, terms: Terms) -> Comparison:
    line = each.result.line
    by_word = _pairs(candidate)
    # The meter's own syllables, an extra short at the pause or the end included.
    whole = tuple(w for word in by_word for _, w in word if w is not None)
    feet = terms.feet_of(replace(candidate, word_weights=(whole,), divergences=()))
    ends = [sum(map(len, feet[: i + 1])) for i in range(len(feet))]
    columns: list[Column] = []
    at = 0  # syllables of the meter so far
    for taqti, wazn in (pair for word in by_word for pair in word):
        foot = next((i for i, end in enumerate(ends) if at < end), len(ends) - 1)
        columns.append(Column(taqti, wazn, foot))
        at += wazn is not None
    names = [terms.rukn_names[name] for name in candidate.feet_found]
    widths = [sum(c.foot == i for c in columns) for i in range(len(names))]
    broken = {i for i, word in enumerate(by_word) if any(a != b for a, b in word)}
    return Comparison(
        tuple(word_cells(line.raw, line.words, by_word, broken)),
        tuple(columns),
        tuple(Cell(n, w, i) for i, (n, w) in enumerate(zip(names, widths, strict=True)) if w),
    )


def _pairs(candidate: MeterCandidate) -> list[list[tuple[int | None, int | None]]]:
    """By word, each syllable of the line beside the meter's."""
    left = list(candidate.divergences)
    last = len(candidate.word_weights) - 1
    at = 0  # index into the line's own weights

    def missing(word: int) -> Iterator[tuple[int | None, int | None]]:
        while (
            left
            and left[0].kind is DivergenceKind.MISSING_SYLLABLE
            and left[0].position == at
            and (left[0].word_index <= word or word == last)
        ):
            yield None, left.pop(0).expected

    found: list[list[tuple[int | None, int | None]]] = []
    for word, weights in enumerate(candidate.word_weights):
        own: list[tuple[int | None, int | None]] = []
        for weight in weights:
            own.extend(missing(word))
            if left and left[0].position == at:
                gone = left.pop(0)
                extra = gone.kind is DivergenceKind.EXTRA_SYLLABLE
                own.append((weight, None if extra else gone.expected))
            else:
                own.append((weight, weight))
            at += 1
        own.extend(missing(word))
        found.append(own)
    return found
