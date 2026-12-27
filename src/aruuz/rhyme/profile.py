"""The letters of one qafiya word around a given rawi."""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Final

from aruuz.core import WEIGHT_LONG, WEIGHT_SHORT
from aruuz.scansion.letters import (
    ALIF,
    ALIF_MADD,
    DIACRITICS,
    DO_CHASHMI_HE,
    HE,
    JAZM,
    PESH,
    SHADD,
    SHORT_VOWEL_MARKS,
    ZABAR,
    ZER,
)

# with the ye or waw that only carries it: لیلیٰ, or لیلٰی as dictionaries write it
_KHARI: Final = re.compile("[یوے]\u0670|\u0670[یو]$|\u0670")
_GLIDES: Final = frozenset("ویؤ")
GHUNNA: Final = "ں"
_VOWEL_LETTERS: Final = frozenset("اآویےؤ")
_PLAIN: Final = {ALIF_MADD: ALIF, "ؤ": "و"}
_LENGTHENED: Final = {"": ALIF, ZABAR: ALIF, ZER: "ے", PESH: "و"}


@dataclass(frozen=True)
class Unit:
    letter: str  # with its do-chashmi he
    marks: frozenset[str] = frozenset()

    @property
    def vowel(self) -> str:
        """The mark of the short vowel after this letter."""
        return next(iter(self.marks & SHORT_VOWEL_MARKS), "")


class Before(Enum):
    """What stands before the rawi."""

    NOTHING = 0  # it is a long vowel itself, or the first letter
    RIDF = 1
    QAID = 2
    SHORT_VOWEL = 3
    UNKNOWN = 4  # qaid or a consonant with a vowel: the spelling does not say


@dataclass(frozen=True)
class Profile:
    rawi: str
    sound: str  # long aa for alif and a silent he
    before: Before
    ridf: str = ""
    ridf_e_zaid: str = ""
    qaid: str = ""
    tasis: str = ""
    dakhil: str = ""
    vowel: str = ""  # before the ridf, qaid or rawi, if it is on record


def units_of(word: str) -> tuple[Unit, ...]:
    """Letters with their marks; a khari zabar is written out as an alif."""
    units: list[Unit] = []
    text = _KHARI.sub(ALIF, word)
    for previous, char in zip(" " + text, text, strict=False):
        if units and char == DO_CHASHMI_HE:
            units[-1] = Unit(units[-1].letter + char, units[-1].marks)
        elif units and char in DIACRITICS:
            if previous == "ؤ":
                continue  # its pesh only repeats the vowel it stands for
            units[-1] = Unit(units[-1].letter, units[-1].marks | {char})
        elif char.isalpha():
            units.append(Unit(char))
    return tuple(units)


def is_long_vowel(units: Sequence[Unit], i: int) -> bool:
    unit = units[i]
    if unit.letter == ALIF_MADD:
        return True
    if i == 0:
        return False
    if unit.letter in (ALIF, "ے"):
        return True
    if unit.vowel or SHADD in unit.marks:
        return False
    if unit.letter not in _GLIDES:
        return False
    last = i + 1 == len(units)
    after_aa = units[i - 1].letter == ALIF_MADD or (i > 1 and units[i - 1].letter == ALIF)
    if after_aa and (last or unit.letter != "ؤ"):
        return False  # after an alif it is a consonant: لگاؤ, ولایت (but طاؤس)
    if last:
        return True
    following = units[i + 1].letter
    if following == HE and i + 2 == len(units):
        return False  # جلوہ
    return following not in _VOWEL_LETTERS


def profiles(
    units: Sequence[Unit], weights: Sequence[int], whole: bool
) -> tuple[Profile, ...]:
    """Every profile the word may have with its last unit as rawi.

    The final he of a short word may be silent (نہ, وہ) or not (رہ, گرہ), and a waw or
    ye before the rawi a vowel or a consonant.
    """
    own = _profile(units, weights, whole)
    if whole and _may_be_consonant(units, weights):
        rawi = units[-1].letter
        return own, Profile(rawi, rawi, Before.SHORT_VOWEL)
    if not whole or units[-1].letter != HE:
        return (own,)
    if len(units) == 2:
        return Profile(HE, _LENGTHENED[units[0].vowel], Before.NOTHING), own
    if len(units) == 3 and own.before is Before.NOTHING:
        spoken = Before.SHORT_VOWEL
        return own, Profile(HE, HE, spoken, vowel=units[1].vowel)
    return (own,)


def _profile(units: Sequence[Unit], weights: Sequence[int], whole: bool) -> Profile:
    """The profile with the last unit as rawi.

    ``weights`` are those of the word, if known; they tell whether two final
    consonants share a syllable.  ``whole`` is False if an ending was cut off.
    """
    at = len(units) - 1
    rawi = units[at]
    if is_long_vowel(units, at) or (whole and _is_silent_he(units)):
        is_aa = rawi.letter in (ALIF, ALIF_MADD, HE)
        vowel = "" if is_aa or at == 0 else units[at - 1].vowel
        letter = _PLAIN.get(rawi.letter, rawi.letter)
        return Profile(letter, ALIF if is_aa else letter, Before.NOTHING, vowel=vowel)
    if at == 0:
        return Profile(rawi.letter, rawi.letter, Before.NOTHING)
    if is_long_vowel(units, at - 1):
        return _with_ridf(units, at - 1, "")
    last = units[at - 1]
    if last.vowel:
        sakin = False
    elif whole and weights and at >= 2:  # these are surer than a jazm
        sakin = weights[-1] == WEIGHT_SHORT
    elif JAZM in last.marks:
        sakin = True
    else:
        sakin = at < 1 or None
    if not sakin:
        after_alif = at >= 2 and units[at - 2].letter in (ALIF, ALIF_MADD) and at - 2 >= 0
        tasis = ALIF if after_alif and is_long_vowel(units, at - 2) else ""
        before = Before.UNKNOWN if sakin is None and at >= 2 else Before.SHORT_VOWEL
        return Profile(
            rawi.letter,
            rawi.letter,
            before,
            tasis=tasis,
            dakhil=last.letter if tasis else "",
            vowel=last.vowel,
        )
    if at >= 2 and is_long_vowel(units, at - 2):
        return _with_ridf(units, at - 2, last.letter)
    return Profile(
        rawi.letter,
        rawi.letter,
        Before.QAID,
        qaid=last.letter,
        vowel=units[at - 2].vowel if at >= 2 else "",
    )


def _may_be_consonant(units: Sequence[Unit], weights: Sequence[int]) -> bool:
    """Whether the letter before the rawi is a waw or ye that may be no long vowel.

    A long vowel and a consonant leave a short syllable at the end, so the waw of کنول (-=)
    is a consonant.  Some weights of the dictionary lack that syllable (سویر), so this
    only allows it.  Of a word that is not on record, such as اطول, nothing is known.
    """
    if len(units) < 3 or units[-1].letter == GHUNNA:
        return False
    if weights and weights[-1] != WEIGHT_LONG:
        return False
    before, glide = units[-3], units[-2]
    return glide.letter in "وی" and not glide.marks and not before.vowel


def _with_ridf(units: Sequence[Unit], at: int, extra: str) -> Profile:
    rawi, letter = (_PLAIN.get(u.letter, u.letter) for u in (units[-1], units[at]))
    is_aa = letter == ALIF
    return Profile(
        rawi,
        rawi,
        Before.RIDF,
        ridf=letter,
        ridf_e_zaid=extra,
        vowel="" if is_aa or at == 0 else units[at - 1].vowel,
    )


def _is_silent_he(units: Sequence[Unit]) -> bool:
    """he-e-mukhtafi: a final he after a consonant with zabar."""
    if units[-1].letter != HE or len(units) < 3 or is_long_vowel(units, len(units) - 2):
        return False
    return units[-2].vowel in ("", ZABAR)
