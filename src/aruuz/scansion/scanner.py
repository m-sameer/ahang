"""WordScanner port: one compiled reading per word."""

from __future__ import annotations

from collections.abc import Callable
from itertools import product
from typing import Final

from aruuz.core import (
    WEIGHT_FLEX,
    WEIGHT_LONG,
    WEIGHT_SHORT,
    Lexicon,
    NormalizedLine,
    ReadingSource,
    WordReading,
)

from .article import ArticleRules, head_readings
from .letters import ALIF, strip_marks
from .marks import constrain, has_telling_marks
from .normalizer import surface_of
from .spelling import medial_ghunna, spelling_readings
from .syllables import Weights, parse_letters

# A long unknown word may be two known ones written together.  Counted over the
# lexicon, such a cut beats the spelling rules only if both halves are long.
_SHORTEST_COMPOUND: Final = 6
_SHORTEST_PART: Final = 2
_SURE_PART: Final = 4
_HAMZA_YE: Final = "ئے"
_WAW: Final = "و"
_HALF_SPACE: Final = "\u200c"

Spellings = Callable[[str], tuple[str, ...]]  # the marked forms of a word on record


class UrduWordScanner:
    """Lexicon, then compound split, then spelling rules (LEGACY_SPEC §7).

    A word that begins with the Arabic article is read as a compound of two
    parts, its article and its stem, also when the lexicon has it whole.  An
    unknown word with a half-space is read by its parts.  Marks that a word is
    written with rule out the readings that contradict them.
    """

    def __init__(
        self, article: ArticleRules | None = None, spellings: Spellings | None = None
    ) -> None:
        self._article = article
        self._spellings = spellings

    def read(self, line: NormalizedLine, lexicon: Lexicon) -> tuple[WordReading, ...]:
        found: list[WordReading] = []
        for i, word in enumerate(line.words):
            parts = line.raw[word.span.start : word.span.end].split(_HALF_SPACE)
            by_parts = self._by_parts(i, parts, lexicon) if len(parts) > 1 else None
            found.append(by_parts or self._read(i, word.surface, lexicon))
        return tuple(found)

    def _by_parts(self, index: int, raw: list[str], lexicon: Lexicon) -> WordReading | None:
        """A compound cut by half-spaces; ``None`` if it is a word on record or an
        Arabic one with its article, or not cut into words at all."""
        parts = [part for part in map(surface_of, raw) if part]
        word = "".join(parts)
        if len(parts) < 2 or lexicon.lookup(word) is not None:
            return None
        if self._article and self._article.one_token(word, lexicon):
            return None
        each = [self._read(index, part, lexicon) for part in parts]
        whole = dict.fromkeys(
            tuple(w for part in choice for w in part)
            for choice in product(*((r.weights, *r.alternatives) for r in each))
        )
        return _reading(index, tuple(whole), ReadingSource.COMPOUND_SPLIT)

    def _allowed(
        self, index: int, word: str, readings: tuple[Weights, ...], source: ReadingSource
    ) -> WordReading:
        """The readings that the marks of the word leave."""
        if not has_telling_marks(word):
            return _reading(index, readings, source)
        known = self._spellings(word) if self._spellings else ()
        on_record = source is ReadingSource.LEXICON
        return _reading(index, constrain(word, readings, known, on_record), source)

    def _read(self, index: int, surface: str, lexicon: Lexicon) -> WordReading:
        if self._article and (parts := self._article.readings(surface, lexicon)):
            return _reading(index, parts, ReadingSource.COMPOUND_SPLIT)
        entry = lexicon.lookup(surface)
        if entry is not None and not (self._article and self._article.is_marked_compound(surface)):
            return self._allowed(index, surface, entry.readings, ReadingSource.LEXICON)
        if self._article and (parts := self._article.one_token(surface, lexicon)):
            return _reading(index, parts, ReadingSource.COMPOUND_SPLIT)
        if entry is not None:
            return self._allowed(index, surface, entry.readings, ReadingSource.LEXICON)
        if feminine := head_readings(strip_marks(surface), lexicon):  # کعبۃ
            return _reading(index, feminine, ReadingSource.LEXICON)
        izafat = _hamza_izafat(strip_marks(surface), lexicon)
        if izafat:
            return self._allowed(index, surface, izafat, ReadingSource.HEURISTIC)
        # The marks choose among the readings of the bare letters as well.
        both = (*spelling_readings(surface), *spelling_readings(strip_marks(surface)))
        spelled = tuple(dict.fromkeys(both))
        nasal = medial_ghunna(surface)
        if nasal:
            spelled = tuple(dict.fromkeys((*spelled, nasal[0])))
        joined, sure = _split(strip_marks(surface), lexicon)
        if joined and sure:
            # The cut is a guess, so the plain spelling stays available.
            readings = tuple(dict.fromkeys((*joined, *spelled)))
            return self._allowed(index, surface, readings, ReadingSource.COMPOUND_SPLIT)
        if spelled:
            readings = tuple(dict.fromkeys((spelled[0], *joined, *spelled[1:])))
            return self._allowed(index, surface, readings, ReadingSource.HEURISTIC)
        # Digits and Latin carry no Urdu weight; one flexible syllable keeps
        # the word visible without deciding anything about it.
        return _reading(index, ((WEIGHT_FLEX,),), ReadingSource.HEURISTIC)


def _reading(index: int, readings: tuple[Weights, ...], source: ReadingSource) -> WordReading:
    return WordReading(index, readings[0], source, readings[1:])


def _hamza_izafat(word: str, lexicon: Lexicon) -> tuple[Weights, ...]:
    """Readings of a known word in alif or waw with ئے after it (تمنائے).

    A final waw may shorten before it, as any final vowel may (پہلوئے).
    """
    stem = word.removesuffix(_HAMZA_YE)
    if stem == word or stem[-1:] not in (ALIF, _WAW):
        return ()
    entry = lexicon.lookup(stem)
    heads = [r[:-1] for r in entry.readings] if entry else []
    ends = [WEIGHT_LONG] if stem[-1] == ALIF else [WEIGHT_LONG, WEIGHT_SHORT]
    return tuple(dict.fromkeys((*head, end, WEIGHT_FLEX) for end in ends for head in heads))


def _split(word: str, lexicon: Lexicon) -> tuple[tuple[Weights, ...], bool]:
    """Readings of the first cut where both halves are dictionary words, and
    whether the halves are long enough to trust it over the spelling."""
    if len(parse_letters(word)) < _SHORTEST_COMPOUND:
        return (), False
    for cut in range(_SHORTEST_PART, len(word) - _SHORTEST_PART + 1):
        head, tail = lexicon.lookup(word[:cut]), lexicon.lookup(word[cut:])
        if head is not None and tail is not None:
            readings = dict.fromkeys(h + t for h in head.readings for t in tail.readings)
            sure = min(len(parse_letters(word[:cut])), len(parse_letters(word[cut:])))
            return tuple(readings), sure >= _SURE_PART
    return (), False
