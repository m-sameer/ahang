"""Normalizer port: raw RTL line → word tokens with exact raw spans.

Tokens match the legacy engine (LEGACY_SPEC §6, C-9); the spans are new.
Every kept character carries its raw index, so no step can lose the mapping.
"""

from __future__ import annotations

from typing import Final

from aruuz.core.models import CharSpan, NormalizedLine, WordToken

from .letters import ALIF_MADD, DIACRITICS, DO_CHASHMI_HE, VOWELS

_STRIPPED: Final = frozenset(
    ",\"*'-۔،?!ؔ؟‘()؛;\u200b\u200c\u200d\ufeff.ؒ؎=ؑؓ\ufdfd\ufdfa:’"
    "“”«»\u0610"  # not stripped by the legacy engine (C-16)
)
_NASALS: Final = frozenset("نں")
_STOPS: Final = frozenset("کگتدپبچج")
_VARIANTS: Final = (
    ("ا\u0653", "آ"),
    ("\u06c2", "ہ\u0654"),
    ("\u06c0", "ہ\u0654"),
    ("ﷲ", "للہ"),
)

_Chars = list[tuple[str, int]]  # (character, index into the raw line)


def _split_nasal_coda(word: _Chars) -> list[_Chars]:
    """Split after a stop that closes a vowel + nasal syllable (جھانک|تے)."""
    text = [c for c, _ in word]
    for i in range(1, len(text) - 2):
        if text[i] not in _NASALS or text[i + 1] not in _STOPS or text[i - 1] not in VOWELS:
            continue
        if i == 1 and text[0] != ALIF_MADD:
            continue  # an opening alif only carries a short vowel (انجمن)
        cut = i + 3 if text[i + 2] == DO_CHASHMI_HE else i + 2  # an aspirate is one consonant
        rest = text[cut:]
        if all(c in DIACRITICS for c in rest):
            continue  # nothing, or only an izafat mark, follows (C-15)
        if sum(c not in DIACRITICS for c in rest) == 1 and rest[0] not in VOWELS:
            continue  # one consonant is no syllable of its own (آنگن)
        if rest[0] not in VOWELS:  # otherwise the stop opens the next syllable
            return [word[:cut], word[cut:]]
    return [word]


def _canonical(text: str) -> str:
    if text.endswith("ئ"):
        text = text[:-1] + "ی\u0654"
    for variant, canonical in _VARIANTS:
        text = text.replace(variant, canonical)
    return text


class UrduNormalizer:
    """Stateless implementation of :class:`aruuz.core.Normalizer`."""

    def normalize(self, raw: str) -> NormalizedLine:
        chunks: list[_Chars] = [[]]
        for i, char in enumerate(raw):
            if char.isspace():
                chunks.append([])
            elif char not in _STRIPPED:
                chunks[-1].append((char, i))
        # a chunk of bare diacritics is a detached mark, not a word
        chunks = [c for c in chunks if any(char not in DIACRITICS for char, _ in c)]
        text = " ".join(_canonical("".join(c for c, _ in chunk)) for chunk in chunks)
        words = tuple(
            self._token(part) for chunk in chunks for part in _split_nasal_coda(chunk)
        )
        return NormalizedLine(raw=raw, text=text, words=words)

    @staticmethod
    def _token(chars: _Chars) -> WordToken:
        surface = _canonical("".join(c for c, _ in chars))
        return WordToken(
            surface=surface,
            span=CharSpan(chars[0][1], chars[-1][1] + 1),
            has_diacritics=any(c in DIACRITICS for c in surface),
        )
