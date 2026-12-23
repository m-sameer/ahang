"""WordScanner port: one compiled reading per word."""

from __future__ import annotations

from typing import Final

from aruuz.core import (
    WEIGHT_FLEX,
    Lexicon,
    NormalizedLine,
    ReadingSource,
    WordReading,
)

from .letters import strip_marks
from .syllables import Weights, parse_letters, spelling_readings

# The spelling rules look at five letters; a longer unknown word is more
# likely two known ones written together.
_RULE_REACH: Final = 5
_SHORTEST_PART: Final = 2


class UrduWordScanner:
    """Lexicon, then compound split, then spelling rules (LEGACY_SPEC §7)."""

    def read(self, line: NormalizedLine, lexicon: Lexicon) -> tuple[WordReading, ...]:
        return tuple(self._read(i, w.surface, lexicon) for i, w in enumerate(line.words))

    def _read(self, index: int, surface: str, lexicon: Lexicon) -> WordReading:
        entry = lexicon.lookup(surface)
        if entry is not None:
            return _reading(index, entry.readings, ReadingSource.LEXICON)
        spelled = spelling_readings(surface)
        if len(parse_letters(surface)) > _RULE_REACH:
            joined = _split(strip_marks(surface), lexicon)
            if joined:
                # The cut is a guess, so the plain spelling stays available.
                readings = tuple(dict.fromkeys((*joined, *spelled)))
                return _reading(index, readings, ReadingSource.COMPOUND_SPLIT)
        # Digits and Latin carry no Urdu weight; one flexible syllable keeps
        # the word visible without deciding anything about it.
        return _reading(index, spelled or ((WEIGHT_FLEX,),), ReadingSource.HEURISTIC)


def _reading(index: int, readings: tuple[Weights, ...], source: ReadingSource) -> WordReading:
    return WordReading(index, readings[0], source, readings[1:])


def _split(word: str, lexicon: Lexicon) -> tuple[Weights, ...]:
    """Readings of the first cut where both halves are dictionary words."""
    for cut in range(_SHORTEST_PART, len(word) - _SHORTEST_PART + 1):
        head, tail = lexicon.lookup(word[:cut]), lexicon.lookup(word[cut:])
        if head is not None and tail is not None:
            return tuple(dict.fromkeys(h + t for h in head.readings for t in tail.readings))
    return ()
