"""Syllable weights from Urdu orthography.

Pure functions over letters and their diacritics.  They reproduce the
legacy scanners' general rules (LEGACY_SPEC §7) and leave out the
word-specific ones (C-6): every branch here is about letter classes and
marks, never about a particular word.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import Final

from aruuz.core import WEIGHT_FLEX, WEIGHT_LONG, WEIGHT_SHORT

from .letters import (
    ALIF,
    ALIF_MADD,
    DIACRITICS,
    DO_CHASHMI_HE,
    HE,
    JAZM,
    NOON,
    SHADD,
    SHORT_VOWEL_MARKS,
    VOWELS_AND_HE,
    ZABAR,
    strip_marks,
    strip_weightless,
)

Weights = tuple[int, ...]
Letter = tuple[str, frozenset[str]]  # a letter and the marks it carries

S: Final = WEIGHT_SHORT
L: Final = WEIGHT_LONG
X: Final = WEIGHT_FLEX

_LONG_VOWELS: Final = frozenset("ایےو")
_GLIDES: Final = frozenset("یےو")
_ARABIC: Final = "عربی"
_PERSIAN: Final = "فارسی"


def parse_letters(text: str) -> tuple[Letter, ...]:
    """Letters that can carry weight, each with its diacritics."""
    letters: list[Letter] = []
    for char in strip_weightless(text):
        if char in DIACRITICS:
            if letters:
                base, marks = letters[-1]
                letters[-1] = (base, marks | {char})
        elif char.isalpha():
            letters.append((char, frozenset()))
    return tuple(letters)


def weigh_word(word: str) -> Weights:
    """Weights of a word known only by its spelling."""
    letters = parse_letters(word)
    if len(letters) == 2:
        first, last = letters[0][0], letters[1][0]
        if first == ALIF_MADD:
            return (L, S)
        return (X,) if last in VOWELS_AND_HE else (L,)
    weights = _weigh(letters)
    if len(letters) >= 5 and weights[-2:] == (L, L) and letters[-1][0] == "ے":
        return (*weights[:-1], X)
    return weights


def spelling_readings(word: str) -> tuple[Weights, ...]:
    """Every reading of an unknown word, the likeliest first.

    A noon after a long vowel and before a consonant usually only nasalizes
    the vowel and is not counted (کھینچے is ==).  The spelling does not show
    the exceptions (خانگی), so the counted reading stays as an alternative.
    """
    letters = parse_letters(word)
    nasal = "".join(
        letter + "".join(sorted(marks))
        for i, (letter, marks) in enumerate(letters)
        if not _is_nasal(letters, i)
    )
    return tuple(dict.fromkeys(w for w in (weigh_word(nasal), weigh_word(word)) if w))


def _is_nasal(letters: Sequence[Letter], i: int) -> bool:
    letter, marks = letters[i]
    if letter != NOON or marks or not 0 < i < len(letters) - 1:
        return False
    before, after = letters[i - 1][0], letters[i + 1][0]
    after_long_vowel = before == ALIF_MADD or (i > 1 and before in _LONG_VOWELS)
    return after_long_vowel and after not in VOWELS_AND_HE


def weigh_dictionary_word(word: str, taqti: str, language: str = "") -> Weights:
    """Weights of a dictionary word from its syllabified form (``آ + کَر``)."""
    letters = parse_letters(word)
    if len(letters) <= 2:
        return weigh_word(word)
    written = [part for part in re.split(r"[+\s]+", taqti) if part]
    parts = [parse_letters(part) for part in written]
    weights: list[int] = []
    for i, part in enumerate(parts):
        following = written[i + 1] if i + 1 < len(written) else ""
        if language not in (_ARABIC, _PERSIAN) and _may_nasalize(part, following):
            weights.append(X)
        else:
            weights.extend(_weigh_fragment(part))
    if weights and weights[-1] != S and letters[-1][0] in VOWELS_AND_HE:
        keeps_length = (language == _ARABIC and not _ends_in_silent_he(parts)) or (
            language == _PERSIAN and letters[-1][0] == ALIF
        )
        weights[-1] = L if keeps_length else X
    return tuple(weights)


def _may_nasalize(part: Sequence[Letter], following: str) -> bool:
    """Whether a noon may only nasalize its short vowel: before an aspirate.

    Indic words do this (اندھیرا, سنبھلنا), and the spelling does not show it.
    """
    aspirate = strip_marks(following)[1:2] == DO_CHASHMI_HE
    return aspirate and len(part) == 2 and part[0][0] != ALIF_MADD and part[1][0] == NOON


def _ends_in_silent_he(parts: Sequence[Sequence[Letter]]) -> bool:
    """Whether a word ends in he-e-mukhtafi: he after a zabar (جَلْوَہ).

    After any other vowel the he is pronounced (تَوَجُّہ, اللہ).
    """
    last = next((part for part in reversed(parts) if part), ())
    return len(last) > 1 and last[-1][0] == HE and ZABAR in last[-2][1]


def ends_in_vowel(word: str) -> bool:
    """Whether the last letter is a long vowel or he."""
    bare = strip_marks(word)
    return bool(bare) and bare[-1] in VOWELS_AND_HE


# ---------------------------------------------------------------------------


def _short(letter: Letter) -> bool:
    return not SHORT_VOWEL_MARKS.isdisjoint(letter[1])


def _jazm(letter: Letter) -> bool:
    return JAZM in letter[1]


def _marked(letters: Sequence[Letter]) -> bool:
    return any(marks for _, marks in letters)


def _weigh_fragment(letters: Sequence[Letter]) -> Weights:
    """A dictionary syllable group.  A two-letter one is long, whether a
    consonant (جَل) or a long vowel (نا) ends it; after a he it is flexible.
    The caller loosens a word-final vowel."""
    if len(letters) == 2:
        if letters[0][0] == ALIF_MADD:
            return (L, S)
        return (X,) if letters[1][0] == HE and letters[0][0] not in _GLIDES else (L,)
    return _weigh(letters)


def _weigh(letters: Sequence[Letter]) -> Weights:
    match len(letters):
        case 0:
            return ()
        case 1:
            return (L,) if letters[0][0] == ALIF_MADD else (S,)
        case 2:
            return (L, S) if letters[0][0] == ALIF_MADD else (L,)
        case 3:
            return _ghunna(letters, _three(letters))
        case 4:
            return _ghunna(letters, _four(letters))
        case _:
            return _many(letters)


def _three(letters: Sequence[Letter]) -> Weights:
    a, b, c = letters
    if _marked(letters):
        if _jazm(b):
            return (L, S, S) if a[0] == ALIF_MADD else (L, S)
        if _short(b):
            return (S, L)
        if SHADD in b[1]:
            return (L, L)
        if c[0] in VOWELS_AND_HE and (c[0] == ALIF or b[0] != ALIF):
            return (S, L)
        return (L, S)
    if a[0] == ALIF_MADD:
        return (L, L)
    if b[0] == ALIF:
        return (L, S)
    if c[0] == ALIF or c[0] in _GLIDES:
        return (S, L)
    if b[0] in VOWELS_AND_HE:
        return (L, S)
    return (S, L)


def _four(letters: Sequence[Letter]) -> Weights:
    a, b, c, d = letters
    if a[0] == ALIF_MADD:
        return (L, *_weigh(letters[1:]))
    if not _marked(letters):
        if c[0] in VOWELS_AND_HE and d[0] != ALIF and b[0] not in VOWELS_AND_HE:
            return (S, L, S)
        return (L, L)
    if b[0] == ALIF:
        return (L, S, S) if _jazm(c) else (L, L)
    if c[0] == ALIF:
        return (S, L, S)
    if b[0] in "وی":
        if d[0] == "ت" and _jazm(d):
            return (L, S)
        if _short(b):
            return (S, L, S)
        return (L, S, S) if _jazm(c) else (L, L)
    if _short(a):
        if _short(b):
            return (S, L, S) if c[0] in VOWELS_AND_HE or _jazm(c) else (S, S, L)
        if _jazm(b):
            return (L, L)
        if _jazm(c) or d[0] not in "ای":
            return (S, L, S)
        return (S, S, L)
    if _jazm(b):
        return (L, L) if _jazm(c) else (L, S, S)
    if _jazm(c) or (c[0] in VOWELS_AND_HE and not _short(c)):
        return (S, L, S)
    return (L, L)


def _ghunna(letters: Sequence[Letter], weights: Weights) -> Weights:
    """A noon with jazm after a vowel only nasalizes it and drops out."""
    size = len(letters)
    at = next((i for i in (1, 2) if letters[i][0] == NOON and _jazm(letters[i])), None)
    if at is None or at == size - 1:
        return weights
    before = letters[at - 1][0]
    changes: dict[Weights, Weights]
    if at == 1 and before == ALIF_MADD:  # آنت
        changes = {(L, S, S): (L, S), (L, S, L): (L, L)}
    elif before not in VOWELS_AND_HE or (at == 1 and before == ALIF):
        return weights
    elif at == 1:  # ہنس, ہنسا
        changes = {(L, S): (L,), (L, L): (S, L)}
    elif letters[3][0] in VOWELS_AND_HE:
        changes = {(L, S, S): (L, S)}
    else:  # بانگ
        changes = {(L, S, S): (L, S), (L, L): (L, S)}
    return changes.get(weights, weights)


def _many(letters: Sequence[Letter]) -> Weights:
    a, b, c, d, e = letters[:5]
    rest = letters[2:]
    if a[0] == ALIF_MADD:
        return (L, *_weigh(rest))  # the 2nd letter closes the opening syllable
    if _marked(letters):
        if c[0] == ALIF:
            return (S, L, L)
        if b[0] == ALIF:
            return (L, *_weigh(rest))
        if d[0] == ALIF:
            return (S, S, L, S) if _short(b) else (L, L, S)
        if b[0] in "وی":
            if _short(b):
                return (S, S, L, S) if _short(c) else (S, L, L)
            if _short(c):
                return (L, S, L) if _short(d) else (L, L, S)
            if _jazm(c) and _short(d):
                return (L, S, L)
            return (L, *_weigh(rest))
        if c[0] in "وی":
            return (S, S, L, S) if _short(b) and _short(c) else (S, L, L)
        if d[0] in "وی":
            if _short(b) and _short(c):
                return (S, S, S, L) if _short(d) else (S, S, L, S)
            return (S, L, L) if _jazm(c) else (L, L, S)
        if _short(b):
            if not _short(c):
                return (S, L, L)
            return (S, S, S, L) if e[0] == ALIF else (S, S, L, S)
        if _jazm(b):
            return (L, *_weigh(rest))
        if _short(c):
            return (L, S, L)
    if c[0] == ALIF:
        return (S, L, L)
    if b[0] == ALIF or b[0] in VOWELS_AND_HE:
        # -iye endings (چاہیے, روکیے) and a final vowel both leave the middle short
        if d[0] == ALIF or (d[0] in VOWELS_AND_HE and e[0] not in VOWELS_AND_HE):
            return (L, L, S)
        return (L, S, L) if e[0] in VOWELS_AND_HE else (L, L, S)
    if d[0] == ALIF:
        return (L, L, S)
    if c[0] in VOWELS_AND_HE:
        return (S, L, L)
    if d[0] == "ی" and e[0] == "ت":
        return (L, L, L)  # -iyyat
    if d[0] in VOWELS_AND_HE:
        return (L, L, S)
    if e[0] == ALIF:
        return (S, L, L)
    return (L, S, L) if e[0] in VOWELS_AND_HE else (L, L, S)
