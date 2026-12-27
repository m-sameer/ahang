"""The qafiya by letter (harfi) and by sound (sauti), and how well each line rhymes.

Two letters of one sound rhyme (the user, 2026-12-23), but a reader of scans wants to know
of them: ص for س may be the poet's spelling or a misread letter.  So every rhyming line
gets one :class:`QafiyaStatus`, its letters, and a key of its sounds.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import Final

from aruuz.core import QafiyaAnatomy, QafiyaFaultKind
from aruuz.core.models import CharSpan
from aruuz.scansion.letters import ALIF, ALIF_MADD, DO_CHASHMI_HE, PESH, ZABAR, ZER, strip_marks

from .data import QafiyaData
from .profile import Before, Profile, is_long_vowel, units_of


class QafiyaStatus(StrEnum):
    """How one line rhymes with the others of its poem."""

    EXACT_HARFI = "exact_harfi"  # by the same letters
    VALID_SAUTI = "valid_sauti"  # by the same sounds, in other letters
    PROSODIC_DEFECT = "prosodic_defect"  # one of the faults that the manuals name
    HARD_MISMATCH = "hard_mismatch"  # no rhyme, or no radif


class MismatchKind(StrEnum):
    """Why a line is a hard mismatch."""

    RADIF_MISSING = "radif_missing"
    GHUNNA = "ghunna"  # ن for ں: a consonant for a vowel said through the nose
    ORTHOGRAPHIC = "orthographic"  # the sound is right; only where the policy is strict
    NO_RHYME = "no_rhyme"


class QafiyaPolicy(StrEnum):
    STRICT_HARFI = "strict_harfi"  # a rhyme by sound alone does not count
    ALLOW_SAUTI = "allow_sauti"


@dataclass(frozen=True)
class LineQafiya:
    """The qafiya of one line.  ``span`` is in the raw line, without the radif."""

    line: int
    status: QafiyaStatus
    surface: str = ""  # these are empty if the line does not end in the radif
    span: CharSpan | None = None
    anatomy: QafiyaAnatomy | None = None
    sauti_key: str = ""
    defect: QafiyaFaultKind | None = None
    mismatch: MismatchKind | None = None
    detail: str = ""


# One sign for each sound, after the homophones of qafiya.yaml are folded.  q and k stay
# apart, as do dentals and retroflexes, and ں and ن.
_CONSONANTS: Final = MappingProxyType(
    {
        "ب": "b", "پ": "p", "ت": "t", "ٹ": "ʈ", "ج": "dʒ", "چ": "tʃ", "خ": "x",
        "د": "d", "ڈ": "ɖ", "ر": "r", "ڑ": "ɽ", "ز": "z", "ژ": "ʒ", "س": "s", "ش": "ʃ",
        "ع": "ʕ", "غ": "ɣ", "ف": "f", "ق": "q", "ک": "k", "گ": "ɡ", "ل": "l", "م": "m",
        "ن": "n", "ں": "̃", "و": "ʋ", "ؤ": "ʋ", "ہ": "h", "ی": "j", "ئ": "ʔ", "ء": "ʔ",
    }
)  # fmt: skip
_GHUNNA: Final = frozenset("نں")
_AA: Final = "aː"
_SHORT: Final = MappingProxyType({ZABAR: "a", ZER: "i", PESH: "u", "": "V"})
# By the vowel mark before the letter.  Without one the length is known and the kind is
# not: نور in a text without marks may be nuur or nor.
_LONG: Final = MappingProxyType(
    {
        ("و", PESH): "uː", ("و", ZABAR): "ɔː", ("و", ""): "Uː", ("و", ZER): "Uː",
        ("ی", ZER): "iː", ("ی", ZABAR): "ɛː", ("ی", ""): "Iː", ("ی", PESH): "Iː",
        ("ے", ZER): "eː", ("ے", ZABAR): "ɛː", ("ے", ""): "Eː", ("ے", PESH): "Eː",
    }
)  # fmt: skip


def sauti_key(profile: Profile, ending: str, data: QafiyaData) -> str:
    """The sounds that must be the same in every line: from the vowel before the rawi,
    ridf or qaid to the end.  Not the tasis and dakhil, which Urdu lets vary.

    A capital stands for a vowel that is not on record: V for a short one."""

    def consonant(letter: str) -> str:
        base = letter.removesuffix(DO_CHASHMI_HE)
        sound = data.sound_of(base)
        return _CONSONANTS.get(sound, sound) + ("ʰ" if base != letter else "")

    def long(letter: str, vowel: str) -> str:
        return _AA if letter in (ALIF, ALIF_MADD) else _LONG.get((letter, vowel), letter)

    whole = units_of(profile.rawi + ending)
    after = "".join(
        long(unit.letter, whole[i - 1].vowel)
        if is_long_vowel(whole, i)
        else consonant(unit.letter)
        for i, unit in enumerate(whole)
        if i > 0
    )
    if profile.before is Before.NOTHING:
        if profile.sound == ALIF:  # also a silent he: پردہ
            return _AA + after
        if (profile.sound, profile.vowel) in _LONG:  # the he of وہ only carries the vowel
            return long(profile.sound, profile.vowel) + after
        return consonant(profile.rawi) + after
    if profile.before is Before.RIDF:
        head = long(profile.ridf, profile.vowel)
        return head + (consonant(profile.ridf_e_zaid) if profile.ridf_e_zaid else "") + (
            consonant(profile.rawi) + after
        )
    qaid = consonant(profile.qaid) if profile.qaid else ""
    return _SHORT[profile.vowel] + qaid + consonant(profile.rawi) + after


def _written(profile: Profile, surface: str, ending: str) -> tuple[str, str, str]:
    """The letters that must be the same.  A khari zabar is an alif to the ear and is
    written on a ye: دعویٰ is not دعوا."""
    rawi = profile.rawi
    if profile.sound == ALIF and not ending:
        rawi = strip_marks(surface)[-1:] or rawi
    return "ا" if rawi == ALIF_MADD else rawi, profile.ridf_e_zaid, profile.qaid


@dataclass(frozen=True)
class Judged:
    """What the engine found in one line that has the radif."""

    line: int
    surface: str
    span: CharSpan
    anatomy: QafiyaAnatomy
    profile: Profile
    fault: QafiyaFaultKind | None
    detail: str = ""


def judge(
    found: Sequence[Judged],
    reference: Profile,
    ending: str,
    data: QafiyaData,
    policy: QafiyaPolicy = QafiyaPolicy.ALLOW_SAUTI,
) -> tuple[LineQafiya, ...]:
    """The status of each line.  The letters are those that most of the rhyming lines
    write, so that it is the odd one that is named."""
    written = [_written(f.profile, f.surface, ending) for f in found]
    sound = [w for f, w in zip(found, written, strict=True) if f.fault is None]
    usual = Counter(sound).most_common(1)[0][0] if sound else ("", "", "")

    def status(f: Judged, own: tuple[str, str, str]) -> tuple[QafiyaStatus, str]:
        if f.fault is QafiyaFaultKind.IKFA and not data.are_near(reference.rawi, f.profile.rawi):
            return QafiyaStatus.HARD_MISMATCH, f.detail
        if f.fault is not None:
            return QafiyaStatus.PROSODIC_DEFECT, f.detail
        # A letter that only one of them has is no other spelling: the engine has let it be.
        pairs = [f"{a} / {b}" for a, b in zip(usual, own, strict=True) if a and b and a != b]
        kind = QafiyaStatus.VALID_SAUTI if pairs else QafiyaStatus.EXACT_HARFI
        return kind, ", ".join(pairs)

    lines: list[LineQafiya] = []
    for f, own in zip(found, written, strict=True):
        kind, detail = status(f, own)
        mismatch: MismatchKind | None = None
        if kind is QafiyaStatus.HARD_MISMATCH:
            is_ghunna = {reference.rawi, f.profile.rawi} == _GHUNNA
            mismatch = MismatchKind.GHUNNA if is_ghunna else MismatchKind.NO_RHYME
        elif kind is QafiyaStatus.VALID_SAUTI and policy is QafiyaPolicy.STRICT_HARFI:
            kind, mismatch = QafiyaStatus.HARD_MISMATCH, MismatchKind.ORTHOGRAPHIC
        lines.append(
            LineQafiya(
                f.line,
                kind,
                f.surface,
                f.span,
                f.anatomy,
                sauti_key(f.profile, ending, data),
                f.fault if kind is QafiyaStatus.PROSODIC_DEFECT else None,
                mismatch,
                detail,
            )
        )
    return tuple(lines)
