"""Urdu letter classes shared by the scansion modules (orthography only)."""

from __future__ import annotations

from typing import Final

SHADD: Final = "\u0651"
ZER: Final = "\u0650"
JAZM: Final = "\u0652"
ZABAR: Final = "\u064e"
HE: Final = "ہ"
DO_CHASHMI_HE: Final = "ھ"
PESH: Final = "\u064f"
HAMZA_ABOVE: Final = "\u0654"
LAM: Final = "ل"
KHARI_ZABAR: Final = "\u0670"  # a long aa
KHARI_ZER: Final = "\u0656"  # a long ii with no letter of its own (بِہٖ)
ULTA_PESH: Final = "\u0657"  # a long uu with no letter of its own (لَہٗ)
GHUNNA_MARK: Final = "\u0658"  # on a noon that only nasalizes: ن٘

SHORT_VOWEL_MARKS: Final = frozenset({ZER, ZABAR, PESH})
IZAFAT_MARKS: Final = frozenset({ZER, HAMZA_ABOVE, "\u06c2"})

# shadd, zer, jazm, khari zer, ulta pesh, noon ghunna mark, khari zabar, do zabar,
# do pesh, do zer, zabar, pesh, hamza above
DIACRITICS: Final = frozenset(
    "\u0651\u0650\u0652\u0656\u0657\u0658\u0670\u064b\u064c\u064d\u064e\u064f\u0654"
)

ALIF: Final = "ا"
ALIF_MADD: Final = "آ"
ALIF_HAMZA: Final = "أ"
NOON: Final = "ن"
VOWELS_AND_HE: Final = frozenset("ایےوہؤ")  # a word-final one gives a flexible syllable
VOWELS: Final = frozenset("اآایوے")

_NO_MARKS: Final = {ord(c): None for c in DIACRITICS}
_NO_ASPIRATE_OR_GHUNNA: Final = {0x06BE: None, 0x06BA: None}


def strip_marks(text: str) -> str:
    """Remove diacritics."""
    return text.translate(_NO_MARKS)


def with_plain_alif(text: str) -> str:
    """تأثیر as تاثیر, which is how the dictionary has most such words."""
    return text.replace(ALIF_HAMZA, ALIF)


def final_marks(word: str) -> str:
    """The diacritics on a word's last letter, in whatever order they were typed."""
    return word[len(word.rstrip("".join(DIACRITICS))) :]


def cut_after(word: str, letters: int) -> tuple[str, str]:
    """The word in two after so many letters; marks stay with the letter they are on."""
    seen = 0
    for at, char in enumerate(word):
        if char not in DIACRITICS:
            if seen == letters:
                return word[:at], word[at:]
            seen += 1
    return word, ""


def strip_weightless(text: str) -> str:
    """Remove do-chashmi he and noon ghunna, which carry no weight."""
    return text.translate(_NO_ASPIRATE_OR_GHUNNA)
