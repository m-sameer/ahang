"""Scan results arranged for the templates.  Layout only; no prosody."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from aruuz.core import Meter, MeterCandidate, ScanResult, WordToken

from ..poems import PoemScan
from ..serialize import Terms
from . import labels


@dataclass(frozen=True)
class Cell:
    text: str
    width: int  # in syllables
    foot: int = 0
    marked: bool = False


@dataclass(frozen=True)
class Taqti:
    """Three rows over the same columns: words, syllables, feet."""

    words: tuple[Cell, ...]
    syllables: tuple[Cell, ...]
    feet: tuple[Cell, ...]


@dataclass(frozen=True)
class Nearest:
    meter: Meter
    problems: tuple[str, ...]


@dataclass(frozen=True)
class LineView:
    number: int
    pieces: tuple[tuple[str, bool], ...]  # the raw line, cut where words are marked
    has_words: bool
    follows: bool
    meter: Meter | None
    taqti: Taqti | None
    licenses: tuple[str, ...]
    others: tuple[Meter, ...]
    nearest: tuple[Nearest, ...]
    split: str  # the word that runs over the middle of the line, if any


def poem_view(scanned: PoemScan, terms: Terms) -> list[LineView]:
    pairs = zip(scanned.results, scanned.followed, strict=True)
    return [line_view(n, result, follows, terms) for n, (result, follows) in enumerate(pairs, 1)]


def line_view(number: int, result: ScanResult, follows: bool, terms: Terms) -> LineView:
    raw, words = result.line.raw, result.line.words
    first = result.candidates[0] if result.candidates else None
    best = result.dominant
    split = terms.split_word(best) if best else None
    broken = {d.word_index for d in first.divergences} if first else set()
    return LineView(
        number=number,
        pieces=_pieces(raw, words, broken),
        has_words=bool(words),
        follows=follows,
        meter=best.meter if best else None,
        taqti=_taqti(raw, words, first, broken, terms) if first else None,
        licenses=tuple(
            f"{labels.LICENSES[u.kind]}: {raw_word(raw, words[u.word_index])}"
            for u in best.licenses
        )
        if best
        else (),
        others=tuple(c.meter for c in result.candidates[1:]) if best else (),
        nearest=() if best else tuple(_nearest(raw, words, c) for c in result.candidates),
        split=raw_word(raw, words[split]) if split is not None else "",
    )


def raw_word(raw: str, word: WordToken) -> str:
    return raw[word.span.start : word.span.end]


def _pieces(
    raw: str, words: Sequence[WordToken], marked: set[int]
) -> tuple[tuple[str, bool], ...]:
    pieces: list[tuple[str, bool]] = []
    at = 0
    for index, word in enumerate(words):
        if index in marked and word.span.start >= at:
            pieces += [(raw[at : word.span.start], False), (raw_word(raw, word), True)]
            at = word.span.end
    return (*pieces, (raw[at:], False))


def _nearest(raw: str, words: Sequence[WordToken], candidate: MeterCandidate) -> Nearest:
    return Nearest(
        candidate.meter,
        tuple(
            labels.divergence(
                d.kind,
                d.expected,
                d.actual,
                raw_word(raw, words[d.word_index]) if d.word_index >= 0 else None,
            )
            for d in candidate.divergences
        ),
    )


def _taqti(
    raw: str,
    words: Sequence[WordToken],
    candidate: MeterCandidate,
    broken: set[int],
    terms: Terms,
) -> Taqti:
    exact = not candidate.divergences
    feet = terms.feet_of(candidate) if exact else ()
    foot_of = [i for i, foot in enumerate(feet) for _ in foot]
    weights = [w for word in candidate.word_weights for w in word]
    names = [terms.rukn_names[name] for name in candidate.feet_found]
    return Taqti(
        words=tuple(word_cells(raw, words, candidate.word_weights, broken)),
        syllables=tuple(
            Cell(labels.weight(w), 1, foot_of[i] if exact else 0) for i, w in enumerate(weights)
        ),
        feet=tuple(
            Cell(name, len(foot), i)
            for i, (name, foot) in enumerate(zip(names, feet, strict=True))
        )
        if exact
        else (),
    )


def word_cells(
    raw: str,
    words: Sequence[WordToken],
    weights: Sequence[Sequence[object]],
    broken: set[int],
) -> list[Cell]:
    """One cell per word; a word without syllables shares its neighbour's cell."""
    cells: list[Cell] = []
    start: int | None = None
    marked = False
    for index, (word, own) in enumerate(zip(words, weights, strict=True)):
        start = word.span.start if start is None else start
        marked = marked or index in broken
        if own:
            cells.append(Cell(raw[start : word.span.end], len(own), marked=marked))
            start, marked = None, False
    if start is not None and cells:  # trailing words without syllables
        last = cells.pop()
        text = f"{last.text} {raw[start : words[-1].span.end]}"
        cells.append(Cell(text, last.width, marked=last.marked or marked))
    return cells
