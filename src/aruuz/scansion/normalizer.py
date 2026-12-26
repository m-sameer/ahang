"""Normalizer port: raw RTL line → word tokens with exact raw spans.

Tokens match the legacy engine (LEGACY_SPEC §6, C-9); the spans are new.
Every kept character carries its raw span, so no step can lose the mapping.
Keyboards and editors write one letter in several ways; each gets one form here,
so that no later step has to know of the others.
"""

from __future__ import annotations

import unicodedata
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, replace
from functools import cache
from typing import Final

from aruuz.core.models import CharSpan, NormalizedLine, WordToken

from .letters import (
    ALIF,
    ALIF_HAMZA,
    ALIF_MADD,
    DIACRITICS,
    DO_CHASHMI_HE,
    HAMZA_ABOVE,
    VOWELS,
)

_STRIPPED: Final = frozenset(
    ",\"*'-۔،?!ؔ؟‘()؛;\u200b\u200c\u200d\ufeff.ؒ؎=ؑؓ\ufdfd\ufdfa:’"
    "“”«»\u0610"  # not stripped by the legacy engine (C-16)
    "\u0640"  # tatweel only stretches the line
)
_HALF_SPACE: Final = "\u200c"
_NASALS: Final = frozenset("نں")
_STOPS: Final = frozenset("کگتدپبچج")
_FORMS: Final = {
    "ي": "ی",  # arabic yeh
    "ى": "ی",  # alif maqsura
    "ك": "ک",
    "ه": "ہ",
    "\u06d5": "ہ",  # ae
    "ة": "ۃ",
    "ٱ": "ا",
    "ۂ": "ہ\u0654",
    "ۀ": "ہ\u0654",
    "ۓ": "ے\u0654",
    "\u0674": "\u0654",  # high hamza, typed for the izafat
    "ﷲ": "للہ",
}
# a letter and the sign above it that together are another letter
_COMPOSED: Final = {
    (ALIF, "\u0653"): ALIF_MADD,
    (ALIF, HAMZA_ABOVE): ALIF_HAMZA,
    (ALIF, "\u0655"): "إ",
    ("و", HAMZA_ABOVE): "ؤ",
}
_ABOVE: Final = DIACRITICS | {sign for _, sign in _COMPOSED}  # stand on a letter
_YE: Final = "ی"
_YE_HAMZA: Final = "ئ"
_BARI_YE: Final = "ے"
_CARRIERS: Final = frozenset("اوہیےء") | DIACRITICS  # a hamza on these is not of a ye


@dataclass(frozen=True)
class _Char:
    char: str
    start: int  # the raw characters it stands for
    end: int


_Chars = list[_Char]


def _is_empty(char: str) -> bool:
    return char in _STRIPPED or unicodedata.category(char) == "Cf"  # direction marks


@cache
def _forms(char: str) -> str:
    """The letters a raw character stands for; none if it carries nothing."""
    if _is_empty(char):
        return ""
    if char in _FORMS:
        return _FORMS[char]
    if "\ufb50" <= char <= "\ufeff":  # letters in the shape they have in a word
        plain = unicodedata.normalize("NFKC", char)
        # A mark comes with a tatweel to stand on, and there are shaped commas too.
        return "".join(_FORMS.get(c, c) for c in plain if not (c.isspace() or _is_empty(c)))
    return char


def _letters(raw: Iterable[tuple[int, str]]) -> _Chars:
    """The characters of one word, each letter in its one form."""
    word: _Chars = []
    has_hamza = False
    for i, char in raw:
        for form in _forms(char):
            if form not in _ABOVE:
                word.append(_Char(form, i, i + 1))
                continue
            base = next((n for n in range(len(word) - 1, -1, -1) if not _is_mark(word[n])), None)
            if base is None:
                continue  # a mark with no letter to stand on
            whole = _COMPOSED.get((word[base].char, form))
            if whole is not None:
                word[base] = _Char(whole, word[base].start, i + 1)
                continue
            has_hamza |= form == HAMZA_ABOVE
            word.append(_Char(form, i, i + 1))
    if [c.char for c in word[-2:]] == [_BARI_YE, HAMZA_ABOVE]:  # جاۓ is جائے
        whole = replace(word[-2], end=word[-1].end)
        return [*word[:-2], replace(whole, char=_YE_HAMZA), whole]
    return list(_joined_ye(word)) if has_hamza else word


def _joined_ye(word: _Chars) -> Iterator[_Char]:
    """A hamza over a ye inside a word makes it ئ; at the end it is an izafat."""
    skip = -1
    for n, each in enumerate(word):
        if n == skip:
            continue
        # مٔے is مئے with its hamza typed as a mark
        before_ye = each.char == HAMZA_ABOVE and [c.char for c in word[n + 1 :]] == ["ے"]
        if before_ye and n and word[n - 1].char not in _CARRIERS:
            each = replace(each, char=_YE_HAMZA)
        after = next((m for m in range(n + 1, len(word)) if not _is_mark(word[m])), len(word))
        if each.char == _YE and after < len(word):
            hamza = next((m for m in range(n + 1, after) if word[m].char == HAMZA_ABOVE), None)
            if hamza is not None:
                skip = hamza
                yield replace(each, char=_YE_HAMZA, end=word[hamza].end)
                continue
        yield each


def _is_mark(each: _Char) -> bool:
    return each.char in DIACRITICS


def _split_nasal_coda(word: _Chars, raw: str) -> list[_Chars]:
    """Split after a stop that closes a vowel + nasal syllable (جھانک|تے), but not
    where a half-space already parts the two (خوںگشتہ)."""
    text = [c.char for c in word]
    for i in range(1, len(text) - 2):
        if text[i] not in _NASALS or text[i + 1] not in _STOPS or text[i - 1] not in VOWELS:
            continue
        if _HALF_SPACE in raw[word[i].end : word[i + 1].start]:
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


def _surface(word: _Chars) -> str:
    text = "".join(c.char for c in word)
    return f"{text[:-1]}ی\u0654" if text.endswith(_YE_HAMZA) else text


def surface_of(raw: str) -> str:
    """A raw word, or part of one, as the engine writes it."""
    return _surface(_letters(enumerate(raw)))


class UrduNormalizer:
    """Stateless implementation of :class:`aruuz.core.Normalizer`."""

    def normalize(self, raw: str) -> NormalizedLine:
        chunks: list[list[tuple[int, str]]] = [[]]
        for i, char in enumerate(raw):
            if char.isspace():
                chunks.append([])
            else:
                chunks[-1].append((i, char))
        words = [word for chunk in chunks if (word := _letters(chunk))]
        return NormalizedLine(
            raw=raw,
            text=" ".join(map(_surface, words)),
            words=tuple(
                self._token(part) for word in words for part in _split_nasal_coda(word, raw)
            ),
        )

    @staticmethod
    def _token(chars: _Chars) -> WordToken:
        surface = _surface(chars)
        return WordToken(
            surface=surface,
            span=CharSpan(chars[0].start, max(c.end for c in chars)),
            has_diacritics=any(c in DIACRITICS for c in surface),
        )
