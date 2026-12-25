"""A taqti as the pages draw it: the words of a line over two rows of weights,
the line's own and the meter's, over the feet.  Layout only; no prosody.

All rows share the same columns, so a line leaves its meter where the two rows
of weights disagree.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise

from aruuz.core import (
    DivergenceKind,
    LicenseKind,
    MeterCandidate,
    NormalizedLine,
    WordToken,
)
from aruuz.core.models import CharSpan

from ..serialize import Terms

type Mark = tuple[CharSpan, str]  # a stretch of the raw line, and what it is
type Piece = tuple[str, str]  # text, and all that it is
type _Pair = tuple[int | None, int | None]


@dataclass(frozen=True)
class Cell:
    text: str
    width: int  # in columns
    marked: bool = False
    foot: int = 0
    licenses: tuple[LicenseKind, ...] = ()
    opens: bool = False  # a syllable that begins a word


@dataclass(frozen=True)
class Column:
    own: int | None  # None: the line has no syllable here
    wazn: int | None  # None: the meter has no syllable here
    foot: int

    @property
    def differs(self) -> bool:
        return self.own != self.wazn


@dataclass(frozen=True)
class Taqti:
    words: tuple[Cell, ...]
    syllables: tuple[Cell, ...]
    columns: tuple[Column, ...]
    feet: tuple[Cell, ...]

    @property
    def differs(self) -> bool:
        return any(column.differs for column in self.columns)


def taqti(line: NormalizedLine, candidate: MeterCandidate, terms: Terms) -> Taqti:
    by_word = _pairs(candidate)
    columns = _columns(by_word, candidate, terms)
    names = [terms.rukn_names[name] for name in candidate.feet_found]
    widths = [sum(c.foot == i for c in columns) for i in range(len(names))]
    return Taqti(
        tuple(_words(line, by_word)),
        tuple(_syllables(by_word, terms.syllables_of(line, candidate))),
        columns,
        tuple(
            Cell(name, width, foot=i)
            for i, (name, width) in enumerate(zip(names, widths, strict=True))
            if width
        ),
    )


def raw_word(raw: str, word: WordToken) -> str:
    return raw[word.span.start : word.span.end]


def broken(line: NormalizedLine, candidate: MeterCandidate | None) -> list[Mark]:
    """The words where the line leaves the meter."""
    words = {d.word_index for d in candidate.divergences} if candidate else set[int]()
    return [(line.words[index].span, "off") for index in sorted(words)]


def pieces(raw: str, marks: Iterable[Mark]) -> tuple[Piece, ...]:
    """The raw line, cut wherever a mark begins or ends."""
    marks = tuple(marks)
    cuts = sorted({0, len(raw), *(at for span, _ in marks for at in (span.start, span.end))})
    return tuple(
        (
            raw[start:end],
            " ".join(kind for span, kind in marks if span.start <= start and end <= span.end),
        )
        for start, end in pairwise(cuts)
    )


def _pairs(candidate: MeterCandidate) -> list[list[_Pair]]:
    """By word, each syllable of the line beside the meter's."""
    left = list(candidate.divergences)
    last = len(candidate.word_weights) - 1
    at = 0  # index into the line's own weights

    def missing(word: int) -> Iterator[_Pair]:
        while (
            left
            and left[0].kind is DivergenceKind.MISSING_SYLLABLE
            and left[0].position == at
            and (left[0].word_index <= word or word == last)
        ):
            yield None, left.pop(0).expected

    found: list[list[_Pair]] = []
    for word, weights in enumerate(candidate.word_weights):
        own: list[_Pair] = []
        for weight in weights:
            own.extend(missing(word))
            wazn: int | None = weight
            if left and left[0].position == at:
                gone = left.pop(0)
                extra = gone.kind is DivergenceKind.EXTRA_SYLLABLE
                wazn = None if extra else gone.expected
            own.append((weight, wazn))
            at += 1
        own.extend(missing(word))
        found.append(own)
    return found


def _columns(
    by_word: Sequence[Sequence[_Pair]], candidate: MeterCandidate, terms: Terms
) -> tuple[Column, ...]:
    pairs = [pair for word in by_word for pair in word]
    # The meter's own syllables, an extra short at the pause or the end included.
    whole = tuple(wazn for _, wazn in pairs if wazn is not None)
    feet = terms.feet_of(replace(candidate, word_weights=(whole,), divergences=()))
    foot_of = [i for i, foot in enumerate(feet) for _ in foot]
    columns: list[Column] = []
    at = 0  # syllables of the meter so far
    for own, wazn in pairs:
        columns.append(Column(own, wazn, foot_of[min(at, len(foot_of) - 1)]))
        at += wazn is not None
    return tuple(columns)


def _syllables(
    by_word: Sequence[Sequence[_Pair]],
    spoken: Sequence[Sequence[tuple[str, tuple[LicenseKind, ...]]]],
) -> Iterator[Cell]:
    """One cell per syllable, empty where the line has none; a word left whole has one."""
    for own, letters in zip(by_word, spoken, strict=True):
        if len(letters) < sum(weight is not None for weight, _ in own):
            text, kinds = letters[0]
            yield Cell(text, len(own), any(a != b for a, b in own), licenses=kinds, opens=True)
            continue
        left, opens = iter(letters), True
        for weight, wazn in own:
            heard = weight is not None
            text, kinds = next(left) if heard else ("", ())
            yield Cell(text, 1, weight != wazn, licenses=kinds, opens=opens and heard)
            opens = opens and not heard


def _words(line: NormalizedLine, by_word: Sequence[Sequence[_Pair]]) -> list[Cell]:
    """One cell per word; a word without syllables shares its neighbour's cell."""
    cells: list[Cell] = []
    start: int | None = None
    for word, own in zip(line.words, by_word, strict=True):
        start = word.span.start if start is None else start
        if own:
            differs = any(a != b for a, b in own)
            cells.append(Cell(line.raw[start : word.span.end], len(own), differs))
            start = None
    if start is not None and cells:  # trailing words without syllables
        text = f"{cells[-1].text} {line.raw[start : line.words[-1].span.end]}"
        cells[-1] = replace(cells[-1], text=text)
    return cells
