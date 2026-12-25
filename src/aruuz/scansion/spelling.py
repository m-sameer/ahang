"""Syllables of a word from its letters, without a dictionary.

A letter is a consonant or a long vowel by its place, and every vowel opens a
syllable with the consonant before it.  What is left are clusters of
consonants with short vowels that are not written.  Marks settle how a
cluster is cut; without them the usual cut comes first and other common ones
follow as alternatives.  "Usual" was counted over the words of the lexicon.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Final

from aruuz.core import WEIGHT_FLEX, WEIGHT_LONG, WEIGHT_SHORT

from .letters import (
    ALIF,
    ALIF_MADD,
    GHUNNA_MARK,
    HE,
    JAZM,
    KHARI_ZER,
    NOON,
    PESH,
    SHADD,
    SHORT_VOWEL_MARKS,
    ULTA_PESH,
    VOWELS_AND_HE,
    ZABAR,
    ZER,
)
from .syllables import Letter, Weights, parse_letters

S: Final = WEIGHT_SHORT
L: Final = WEIGHT_LONG
X: Final = WEIGHT_FLEX

_HAMZA: Final = "ء"
_VOICING: Final = SHORT_VOWEL_MARKS | {SHADD, KHARI_ZER, ULTA_PESH}  # only on a consonant
_GLIDES: Final = frozenset("ویے")
_LONG_VOWELS: Final = frozenset("اویے")
_SUN_LETTERS: Final = "تثدذرزسشصضطظن"  # lam apart: it doubles itself (اللہ)
_BEFORE_SUN_LETTER: Final = re.compile(
    f"(?<=.)ال{JAZM}?(?=[{_SUN_LETTERS}][{ZER}{ZABAR}{PESH}]?{SHADD})"
)
_LONG_BEFORE_ARTICLE: Final = re.compile(f"(?<={PESH}و|{ZER}ی)ال{JAZM}")
_NO_MARKS: Final[frozenset[str]] = frozenset()
# After a short vowel, a noon before one of these may be only a nasal sound.
_AFTER_GHUNNA: Final = frozenset("وکگسبپجچدڈتٹ")


class Kind(Enum):
    CONSONANT = 0
    VOWEL = 1
    SILENT_HE = 2


class _Place(Enum):
    """Where a cluster stands; the consonant that opens a syllable is not in it."""

    FIRST = 0  # before the first vowel
    INNER = 1  # between two vowels
    LAST = 2  # after the last vowel
    WHOLE = 3  # the word has no vowel


# Cuts of a cluster by its length, the usual one first.
_CUTS: Final[dict[_Place, dict[int, tuple[Weights, ...]]]] = {
    _Place.FIRST: {
        1: ((S,),),
        2: ((L,),),
        3: ((L, S), (S, L)),
        4: ((L, L), (S, L, S), (L, S, S)),
    },
    _Place.INNER: {1: ((S,),), 2: ((L,), (S, S)), 3: ((L, S), (S, L))},
    _Place.LAST: {1: ((S,),), 2: ((L,),), 3: ((S, L), (L, S)), 4: ((S, L, S), (L, L))},
    _Place.WHOLE: {
        1: ((S,),),
        2: ((L,),),
        3: ((S, L), (L, S)),
        4: ((L, L), (S, L, S)),
        5: ((L, S, L), (S, L, L), (L, L, S)),
    },
}


@dataclass(frozen=True)
class Sound:
    letter: str
    marks: frozenset[str]
    kind: Kind

    @property
    def short_vowel(self) -> bool:
        return not SHORT_VOWEL_MARKS.isdisjoint(self.marks)


def spelling_readings(word: str) -> tuple[Weights, ...]:
    """Every reading of an unknown word, the likeliest first.

    A noon after a long vowel and before a consonant usually only nasalizes
    the vowel and is not counted (کھینچے is =x).  The spelling does not show
    the exceptions (خانگی), so the counted reading stays as an alternative.
    """
    letters = _counted(word)
    nasal = [x for i, x in enumerate(letters) if not _is_nasal(letters, i)]
    return tuple(dict.fromkeys(w for ls in (nasal, letters) for w in _readings(sounds_of(ls)) if w))


def medial_ghunna(word: str) -> tuple[Weights, int] | None:
    """The reading in which a noon after the opening short vowel only nasalizes
    it (سنواریں is -=x), with the index of that noon in ``word``.

    Indic words do this and the spelling does not show it (سنوار, but انوار),
    so it is no more than an alternative for a word that is not in the lexicon.
    """
    letters = parse_letters(word)
    if len(letters) < 4 or letters[0][0] in (ALIF, ALIF_MADD):
        return None
    noon, marks = letters[1]
    if noon != NOON or marks or letters[2][0] not in _AFTER_GHUNNA:
        return None
    if letters[2][0] == "و" and not any(x in _LONG_VOWELS for x, _ in letters[3:5]):
        return None  # the waw is a vowel itself (ہنوز)
    readings = _readings(sounds_of([letters[0], *letters[2:]]))
    return (readings[0], word.index(NOON, 1)) if readings[0] else None


def has_silent_lam(word: str) -> bool:
    """Whether an article stands before a sun letter inside a marked word."""
    return _BEFORE_SUN_LETTER.search(word) is not None


def _as_said(word: str) -> str:
    """A marked word without the letters of ال that are written but silent.

    Before a sun letter neither is heard (دارُالشِّفا is dā-rush-shi-fā); a long
    vowel before the article is short, so the lam adds no weight (اُولُوالْعَزْم).
    """
    return _LONG_BEFORE_ARTICLE.sub("", _BEFORE_SUN_LETTER.sub("", word))


def marked_weights(word: str) -> Weights:
    """Weights of a word whose short vowels are all written."""
    word = _as_said(word)
    weights: list[int] = []
    cluster: list[Sound] = []
    after_vowel = False
    letters = _counted(word)
    sounds = sounds_of([x for i, x in enumerate(letters) if not _is_nasal(letters, i)])
    for i, sound in enumerate(sounds):
        if sound.kind is Kind.CONSONANT:
            cluster.append(sound)
            continue
        weights += _cut_by_marks(cluster[:-1], after_vowel)
        if cluster and SHADD in cluster[-1].marks:
            _close(weights)
        weights.append(X if i == len(sounds) - 1 else L)
        cluster, after_vowel = [], True
    return (*weights, *_cut_by_marks(cluster, after_vowel))


def _counted(word: str) -> tuple[Letter, ...]:
    """Letters of a word without any noon that is marked as ghunna."""
    return tuple(x for x in parse_letters(word) if GHUNNA_MARK not in x[1])


def _close(weights: list[int]) -> None:
    """A doubled consonant closes the syllable before it."""
    if weights and weights[-1] == S:
        weights[-1] = L


def _cut_by_marks(cluster: Sequence[Sound], after_vowel: bool) -> Weights:
    weights: list[int] = []
    is_open = False  # the last syllable is a consonant and a short vowel
    for sound in cluster:
        if SHADD in sound.marks and is_open:
            weights[-1], is_open = L, False
        if sound.short_vowel:
            weights.append(S)
            is_open = True
        elif is_open:
            weights[-1], is_open = L, False
        elif SHADD not in sound.marks:
            weights.append(S)
    return tuple(weights)


def _is_nasal(letters: Sequence[Letter], i: int) -> bool:
    letter, marks = letters[i]
    if letter != NOON or marks - {JAZM} or not 0 < i < len(letters) - 1:
        return False
    before, after = letters[i - 1][0], letters[i + 1][0]
    after_long_vowel = before == ALIF_MADD or (i > 1 and before in _LONG_VOWELS)
    return after_long_vowel and after not in VOWELS_AND_HE


def sounds_of(letters: Sequence[Letter]) -> list[Sound]:
    """What each letter stands for by its place."""
    spelled: list[Letter] = []
    for letter, marks in letters:
        if letter == ALIF_MADD:
            spelled += [(_HAMZA, _NO_MARKS), (ALIF, _NO_MARKS)]
        elif letter == "ؤ":
            spelled += [(_HAMZA, _NO_MARKS), ("و", _NO_MARKS)] if not marks else [(letter, marks)]
        else:
            spelled.append((HE if letter in "ۂۀ" else letter, marks))
    for i in range(len(spelled) - 3, -1, -1):  # waw-e-ma'dula: خواری, غمخواری
        (khe, on_khe), (waw, on_waw), (alif, _) = spelled[i : i + 3]
        silent = JAZM not in on_khe and not on_waw  # but اِخْوان
        if (khe, waw, alif) == ("خ", "و", ALIF) and silent and len(spelled) > 3:
            del spelled[i + 1]

    # From the end, because a glide is a consonant when a vowel follows it.
    sounds: list[Sound] = []
    for i in range(len(spelled) - 1, -1, -1):
        letter, marks = spelled[i]
        following = sounds[-1].kind if sounds else None
        kind = _kind(spelled, i, following)
        sounds.append(Sound(letter, marks, kind))
    sounds.reverse()
    # Of two vowels in a row the second starts a syllable of its own.
    for i in range(1, len(sounds)):
        now, before = sounds[i], sounds[i - 1]
        if before.kind is Kind.VOWEL and (
            now.kind is Kind.SILENT_HE or (now.kind is Kind.VOWEL and now.letter != ALIF)
        ):
            sounds[i] = Sound(now.letter, now.marks, Kind.CONSONANT)
    return sounds


def _kind(spelled: Sequence[Letter], i: int, following: Kind | None) -> Kind:
    letter, marks = spelled[i]
    voiced = not _VOICING.isdisjoint(marks)
    if i == 0 or voiced:
        return Kind.CONSONANT
    before, before_marks = spelled[i - 1]
    if letter == ALIF:
        # after zer or pesh it opens a syllable: بِاذن is bi-izn
        opens = before == ALIF or not before_marks.isdisjoint({ZER, PESH})
        return Kind.CONSONANT if opens else Kind.VOWEL
    if letter in _GLIDES:
        opens = following in (Kind.VOWEL, Kind.SILENT_HE)
        return Kind.CONSONANT if opens else Kind.VOWEL
    vowel_before = before_marks & SHORT_VOWEL_MARKS
    if letter == HE and i == len(spelled) - 1 and (not vowel_before or ZABAR in vowel_before):
        return Kind.SILENT_HE
    return Kind.CONSONANT


def _readings(sounds: Sequence[Sound]) -> list[Weights]:
    """The usual cut of every cluster, then each other cut of a single one."""
    slots: list[tuple[Weights, ...]] = []
    size, place = 0, _Place.FIRST
    for i, sound in enumerate(sounds):
        if sound.kind is Kind.CONSONANT:
            size += 1
            continue
        final = i == len(sounds) - 1
        cuts = _cuts(place, max(size - 1, 0))
        if final and size == 4 and place is _Place.FIRST and _is_verb_ending(sounds[i - 1 :]):
            cuts = cuts[::-1]
        slots += [cuts, ((X if final else L,),)]
        size, place = 0, _Place.INNER
        if _ends_in_iyyat(sounds, i):
            slots.append(((L,), ()))
            break
    else:
        slots.append(_cuts(_Place.WHOLE if place is _Place.FIRST else _Place.LAST, size))
    usual = [cuts[0] for cuts in slots]
    readings = [usual]
    for i, cuts in enumerate(slots):
        readings += [[*usual[:i], cut, *usual[i + 1 :]] for cut in cuts[1:]]
    return [tuple(w for part in reading for w in part) for reading in readings]


def _cuts(place: _Place, size: int) -> tuple[Weights, ...]:
    if size == 0:
        return ((),)
    known = _CUTS[place]
    if size in known:
        return known[size]
    return tuple((L, *rest) for rest in _cuts(place, size - 2))


def _is_verb_ending(ending: Sequence[Sound]) -> bool:
    """تا، تے، تی، نا، نے، نی after a stem such as سمجھ, which is -=."""
    return ending[0].letter in "تن" and ending[1].kind is Kind.VOWEL


def _ends_in_iyyat(sounds: Sequence[Sound], i: int) -> bool:
    """The abstract ending of اصلیت: its ye is doubled."""
    return i == len(sounds) - 2 and i > 2 and sounds[i].letter == "ی" and sounds[-1].letter == "ت"
