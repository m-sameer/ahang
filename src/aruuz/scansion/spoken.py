"""Which letters are heard in each syllable of a line that has been scanned.

The weights are the engine's; this only shares a word's letters out among them, as a
taqti is written: آہ کو چاہیے is آ ہ کو چا ہی ئے.  It has no say in any reading.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from functools import lru_cache
from typing import Final

from aruuz.core import WEIGHT_SHORT, LicenseKind, MeterCandidate, NormalizedLine

from .letters import (
    ALIF,
    ALIF_HAMZA,
    ALIF_MADD,
    DIACRITICS,
    DO_CHASHMI_HE,
    GHUNNA_MARK,
    HE,
    IZAFAT_MARKS,
    KHARI_ZABAR,
    KHARI_ZER,
    NOON,
    SHADD,
    ULTA_PESH,
    VOWELS,
)

_WAW: Final = "و"
_YE: Final = "ی"
_NASAL: Final = "ں"
_LONG_MARKS: Final = frozenset({KHARI_ZABAR, KHARI_ZER, ULTA_PESH})
_CLOSING: Final = VOWELS | {HE, "ۂ", "ۓ", "ؤ"}  # letters a syllable may end in as a vowel
_LONG_ALONE: Final = frozenset({ALIF_MADD, "ؤ"})
_MOST_LETTERS: Final = 4  # in one syllable: خواب without its ب is three

# How ill a stretch of letters sits in a syllable.  Only their order matters.
_SLIGHT: Final = 0.4
_ODD: Final = 0.8
_STRAINED: Final = 1.6
_WRONG: Final = 2.5  # one of these, and the word is better left whole


@dataclass(frozen=True)
class _Unit:
    """A letter with its marks, and any ھ or ں after it."""

    text: str
    opens_word: bool = False  # but not the first of the letters shared out
    half: bool = False  # the first of the two sounds of a letter with tashdid
    # An alif that has taken the last letter of the word before.  It is not heard itself,
    # so it is not written: اس انداز is ا سن داز, and بہار آئی is ب ہا را ئی.
    grafted: bool = field(default=False, compare=False)
    # The licenses heard on it.  Not compared: they have no say in how a word is cut.
    licenses: tuple[LicenseKind, ...] = field(default=(), compare=False)

    @property
    def base(self) -> str:
        return self.text[0]


type Syllable = tuple[str, tuple[LicenseKind, ...]]  # its letters, the licenses heard in it


def syllables_of(
    line: NormalizedLine, candidate: MeterCandidate
) -> tuple[tuple[Syllable, ...], ...]:
    """For each word, the letters of each of its weights, with the licenses they show.

    A word whose letters do not fall clearly into its weights is given whole, as one
    piece.  A word without weights has none: its letters are in its neighbour's.
    """
    weights = candidate.word_weights
    shared: list[list[_Unit]] = [[] for _ in weights]
    grafted = {
        used.word_index for used in candidate.licenses if used.kind is LicenseKind.WORD_GRAFTING
    }
    waiting: list[_Unit] = []  # letters heard with the next word
    is_grafted = False  # whether they come of a graft
    last: int | None = None  # the last word with syllables
    for i, word in enumerate(line.words):
        units = _units(word.surface)
        for used in candidate.licenses:
            if used.word_index == i and units:
                at = _place(used.kind, units)
                units[at] = replace(units[at], licenses=(*units[at].licenses, used.kind))
        if not weights[i]:
            if last is not None and not waiting and (word.surface == _WAW or not any(weights[i:])):
                _join(shared[last], units)
            else:
                _join(waiting, units)
            continue
        gives = i in grafted and len(units) > 1 and any(weights[i + 1 :])
        if waiting and is_grafted and units[0].base in (ALIF, ALIF_MADD, ALIF_HAMZA):
            units[0] = replace(units[0], grafted=True)
        _join(shared[i], waiting)
        _join(shared[i], units[:-1] if gives else units)
        is_grafted = gives
        waiting, last = units[-1:] if gives else [], i
    return tuple(
        tuple(
            (
                _text(units[start:end]),
                tuple(dict.fromkeys(kind for u in units[start:end] for kind in u.licenses)),
            )
            for start, end in _share(tuple(units), own)
        )
        if own
        else ()
        for units, own in zip(shared, weights, strict=True)
    )


def _place(kind: LicenseKind, units: Sequence[_Unit]) -> int:
    """The letter of its word on which a license is heard: most often the last."""
    last = len(units) - 1
    if kind is LicenseKind.NASAL_CODA_SPLIT:
        return 0
    if kind is LicenseKind.TASHDID:
        return next((i for i, unit in enumerate(units) if unit.half), last)
    letter = {LicenseKind.NUN_E_GHUNNA: NOON, LicenseKind.WAU_E_MA_DULA: _WAW}.get(kind)
    return next((i for i, unit in enumerate(units) if unit.base == letter), last)


def _join(units: list[_Unit], more: Sequence[_Unit]) -> None:
    for at, unit in enumerate(more):
        opens = unit.opens_word or (at == 0 and bool(units))
        units.append(replace(unit, opens_word=opens))


def _units(word: str) -> list[_Unit]:
    letters: list[str] = []
    opens: set[int] = set()
    for char in word:
        if letters and (char in DIACRITICS or char in (DO_CHASHMI_HE, _NASAL)):
            if char == SHADD and letters[-1][0] == ALIF and len(letters) > 1:
                letters[-2] += char  # سیاّر
            else:
                letters[-1] += char
        elif char.isalpha():
            letters.append(char)
        elif letters:
            opens.add(len(letters))  # a half-space
    units: list[_Unit] = []
    for at, letter in enumerate(letters):
        if SHADD in letter and units:
            aspirate = DO_CHASHMI_HE if DO_CHASHMI_HE in letter else ""
            units.append(_Unit(letter[0] + aspirate, at in opens, half=True))
            units.append(_Unit(letter.replace(SHADD, "")))
        else:
            units.append(_Unit(letter, at in opens))
    return units


@lru_cache(maxsize=20_000)
def _share(units: tuple[_Unit, ...], weights: tuple[int, ...]) -> tuple[tuple[int, int], ...]:
    """The cheapest way to cut the letters into so many syllables: where each begins
    and ends."""
    count = len(units)
    # best[i]: the cost and the cuts of units[i:] over the weights still to come
    best: dict[int, tuple[float, tuple[tuple[int, int], ...]]] = {count: (0.0, ())}
    for place in reversed(range(len(weights))):
        found: dict[int, tuple[float, tuple[tuple[int, int], ...]]] = {}
        for start in range(count):
            for end in range(start + 1, min(count, start + _MOST_LETTERS) + 1):
                if end not in best:
                    continue
                cost = _cost(units[start:end], weights[place], start == 0, end == count)
                if cost >= _WRONG:
                    continue
                total = cost + best[end][0]
                if start not in found or total < found[start][0]:
                    found[start] = (total, ((start, end), *best[end][1]))
        # A letter with tashdid may also be heard once (حدّ).
        for start in range(count - 1):
            if units[start].half and start + 1 in found:
                total = found[start + 1][0] + _ODD
                if start not in found or total < found[start][0]:
                    found[start] = (total, found[start + 1][1])
        best = found
    if 0 in best:
        return best[0][1]
    return ((0, count),)


def _text(units: Sequence[_Unit]) -> str:
    heard = [unit for i, unit in enumerate(units) if not (unit.half and i + 1 < len(units))]
    text = ""
    for i, unit in enumerate(heard):
        if unit.grafted and i:
            text += (ALIF if unit.base == ALIF_MADD else "") + unit.text[1:]
        else:
            text += (" " if unit.opens_word and i else "") + unit.text
    return text


def _cost(units: Sequence[_Unit], weight: int, first: bool, last: bool) -> float:
    letters = [u.base for i, u in enumerate(units) if not (u.half and i + 1 < len(units))]
    cost = 0.0 if len(letters) == len(units) else _ODD
    if not first and letters[0] == ALIF and not units[0].opens_word:
        return _WRONG  # a bare alif inside a word is the vowel of the letter before it
    if not first and letters[0] in (_WAW, _YE) and (len(letters) == 1 or letters[1] not in VOWELS):
        cost += _ODD  # it is more often a vowel too
    if any(unit.opens_word and unit.base != _WAW for unit in units[1:]):
        cost += _SLIGHT
    if weight == WEIGHT_SHORT:
        return cost + _short(letters, units, last)
    return cost + _long(letters, units, not IZAFAT_MARKS.isdisjoint(units[-1].text))


def _short(letters: list[str], units: Sequence[_Unit], last: bool) -> float:
    if len(letters) == 1:
        return _STRAINED if letters[0] == ALIF_MADD else 0.0
    if len(letters) == 2 and letters[1] in _CLOSING:
        ends = last or units[1].opens_word
        return _SLIGHT if ends else _STRAINED  # کی، نہ; within a word ہوا
    return _WRONG


def _long(letters: list[str], units: Sequence[_Unit], izafat: bool) -> float:
    if len(letters) == 1:
        if letters[0] in _LONG_ALONE or not _LONG_MARKS.isdisjoint(units[0].text):
            return 0.0
        return _ODD if izafat else _STRAINED
    if letters[0] == ALIF_MADD:
        return _STRAINED if len(letters) == 2 else _WRONG
    if len(letters) == 2:
        return _ODD if izafat and letters[1] not in _CLOSING else 0.0
    if len(letters) == 3:
        if letters[0] == "خ" and letters[1] == _WAW:
            return 0.0  # خواب
        if letters[1] == _YE and letters[2] in (ALIF, _WAW):
            return _SLIGHT  # کیا، کیوں
        if letters[1] in _CLOSING or GHUNNA_MARK in units[1].text:
            return _STRAINED
        return _WRONG - _SLIGHT / 2
    if letters[1:] == [_YE, _WAW, NOON]:
        return _ODD  # کیونکہ
    return _WRONG
