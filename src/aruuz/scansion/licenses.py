"""Licenses as pure functions from readings to per-word options.

The legacy engine rewrote word codes in place and had to guard against
running twice (C-5).  Here every call starts from the scanner's readings, so
there is nothing to guard.  Conditions come from ``data/licenses.yaml``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final

from pydantic import BaseModel, ConfigDict

from aruuz.core import (
    WEIGHT_FLEX,
    WEIGHT_LONG,
    WEIGHT_SHORT,
    LicenseKind,
    LicenseUsed,
    NormalizedLine,
    ReadingSource,
    WordReading,
    WordToken,
)
from aruuz.core.models import CharSpan

from .letters import (
    DIACRITICS,
    HE,
    IZAFAT_MARKS,
    PESH,
    VOWELS_AND_HE,
    ZABAR,
    ZER,
    strip_marks,
    strip_weightless,
)
from .meter_data import MeterDataError, load_yaml
from .spelling import medial_ghunna
from .syllables import Weights

S: Final = WEIGHT_SHORT
L: Final = WEIGHT_LONG
X: Final = WEIGHT_FLEX

_WAW: Final = "و"
_ARTICLE: Final = "ال"
_CLEAR_VOWELS: Final = frozenset("ایےہ")


class LicenseDecl(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: LicenseKind
    urdu: str
    description: str
    optional: bool = False
    initial_letters: frozenset[str] = frozenset()
    final_letters: frozenset[str] = frozenset()
    blocked_before: frozenset[str] = frozenset()


class _LicensesFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    licenses: tuple[LicenseDecl, ...]


LicenseRules = Mapping[LicenseKind, LicenseDecl]


def load_license_rules(data_dir: Path) -> LicenseRules:
    """Load ``licenses.yaml``; a license that is not declared is not applied."""
    rules: dict[LicenseKind, LicenseDecl] = {}
    for decl in load_yaml(data_dir / "licenses.yaml", _LicensesFile).licenses:
        if decl.kind in rules:
            raise MeterDataError(f"licenses.yaml: duplicate license {decl.kind}")
        rules[decl.kind] = decl
    return rules


@dataclass(frozen=True)
class Option:
    """One way to read a word in its context.  ``weights`` may be empty."""

    weights: Weights
    licenses: tuple[LicenseUsed, ...] = ()
    optional_licenses: int = 0
    is_alternative: bool = False  # not the word's primary reading


def word_options(
    line: NormalizedLine, readings: tuple[WordReading, ...], rules: LicenseRules
) -> tuple[tuple[Option, ...], ...]:
    """Every reading of every word, with the licenses each one relies on."""
    words = line.words
    options = [
        [Option(w, is_alternative=n > 0) for n, w in enumerate((r.weights, *r.alternatives))]
        for r in readings
    ]
    if LicenseKind.NUN_E_GHUNNA in rules:
        for i, reading in enumerate(readings):
            if reading.source is not ReadingSource.LEXICON:
                options[i] = _nasalized(words[i], i, options[i])
    in_lexicon = [r.source is ReadingSource.LEXICON for r in readings]

    # The order is the legacy one (LEGACY_SPEC §8): later rules see the result
    # of earlier ones.
    for i in range(len(words) - 1):
        if LicenseKind.AL_PREFIX_ABSORPTION in rules:
            _absorb_article(words, options, i)
    for i, word in enumerate(words):
        if LicenseKind.IZAFAT in rules and word.surface[-1:] in IZAFAT_MARKS:
            options[i] = _izafat(word, i, options[i], in_lexicon[i])
    for i in range(1, len(words)):
        if LicenseKind.WAW_E_ATF in rules and words[i].surface == _WAW:
            _atf(words, options, i)
    for i in range(len(words) - 1):
        extra = [
            *_grafted(words, options[i], i, rules.get(LicenseKind.WORD_GRAFTING)),
            *_weakened(words, options[i], i, rules.get(LicenseKind.FINAL_VOWEL_WEAKENING)),
        ]
        options[i].extend(extra)
    for i in range(1, len(words)):
        split = words[i - 1].span.end == words[i].span.start
        if split and LicenseKind.NASAL_CODA_SPLIT in rules:
            used = LicenseUsed(LicenseKind.NASAL_CODA_SPLIT, i, words[i].span)
            options[i] = [_with(o, o.weights, used) for o in options[i]]
    return tuple(_unique(o) for o in options)


def _with(option: Option, weights: Weights, used: LicenseUsed, *, optional: bool = False) -> Option:
    return replace(
        option,
        weights=weights,
        licenses=(*option.licenses, used),
        optional_licenses=option.optional_licenses + optional,
    )


def _unique(options: list[Option]) -> tuple[Option, ...]:
    """The first option for each weight sequence; earlier ones need less."""
    seen: dict[Weights, Option] = {}
    for option in options:
        seen.setdefault(option.weights, option)
    return tuple(seen.values())


def _last_letter(word: WordToken) -> CharSpan:
    """Raw span of the word's final character (letter or izafat mark)."""
    return CharSpan(word.span.end - 1, word.span.end)


def _opens_syllable(weights: Weights) -> Weights:
    """The final consonant leaves its syllable and starts a flexible one."""
    if not weights:
        return weights
    return (*weights[:-1], X) if weights[-1] == S else (*weights[:-1], S, X)


def _nasalized(word: WordToken, i: int, options: list[Option]) -> list[Option]:
    """Names the license behind the alternative that drops a medial noon."""
    nasal = medial_ghunna(word.surface)
    if nasal is None:
        return options
    weights, at = nasal
    span = word.span
    if len(word.surface) == span.length:  # nothing was cleaned away, so the index holds
        span = CharSpan(span.start + at, span.start + at + 1)
    used = LicenseUsed(LicenseKind.NUN_E_GHUNNA, i, span)
    return [
        _with(o, o.weights, used) if o.is_alternative and o.weights == weights else o
        for o in options
    ]


def _absorb_article(words: tuple[WordToken, ...], options: list[list[Option]], i: int) -> None:
    word, following = words[i], words[i + 1]
    if not following.surface.startswith(_ARTICLE) or word.surface[-1:] not in (ZABAR, PESH):
        return
    bare = strip_marks(word.surface)
    if not bare:
        return
    start = following.span.start
    used = LicenseUsed(LicenseKind.AL_PREFIX_ABSORPTION, i, CharSpan(start, start + len(_ARTICLE)))

    def close(weights: Weights) -> Weights:
        if not weights:
            return weights
        if bare[-1] in VOWELS_AND_HE or weights[-1] == S:
            return (*weights[:-1], L)
        if _two_consonants(bare):
            return (*weights[:-1], L, L)
        return (*weights[:-1], S, L)

    options[i] = [_with(o, close(o.weights), used) for o in options[i]]
    options[i + 1] = [replace(o, weights=o.weights[1:]) for o in options[i + 1]]


def _izafat(word: WordToken, i: int, options: list[Option], in_lexicon: bool) -> list[Option]:
    bare = strip_marks(word.surface)
    used = LicenseUsed(LicenseKind.IZAFAT, i, _last_letter(word))
    result: list[Option] = []
    for option in options:
        weights = option.weights
        if in_lexicon and len(bare) == 2:
            readings = [(X, X)]
        elif bare[-1:] == HE and word.surface[-1] != ZER and weights[-1:] == (S,):
            readings = [(*weights, X)]  # سلسلۂ: the silent he keeps its short
        elif in_lexicon and bare[-1:] == _WAW and weights[-1:] != (S,):
            # A long waw takes ئے instead, so this one is a consonant (par-ta-ve).
            readings = [_opens_syllable(weights), (*weights[:-1], L, X)]
        elif in_lexicon and bare[-1:] == "ا" and weights[-1:] != (S,):
            readings = [(*weights[:-1], L, X)]
        elif in_lexicon and bare[-1:] == "ی" and weights[-1:] != (S,):
            readings = [_opens_syllable(weights), (*weights, X)]
        else:
            readings = [_opens_syllable(weights)]
        result.extend(_with(option, r, used) for r in readings)
    return result


def _two_consonants(bare: str) -> bool:
    return len(bare) == 2 and _CLEAR_VOWELS.isdisjoint(bare)


def _atf(words: tuple[WordToken, ...], options: list[list[Option]], i: int) -> None:
    bare = strip_marks(words[i - 1].surface)
    if not bare or bare[-1] in ("ا", "ی"):
        return  # after a full vowel the waw stays a syllable of its own
    used = LicenseUsed(LicenseKind.WAW_E_ATF, i, words[i].span)
    options[i - 1] = [
        _with(o, (X, X) if _two_consonants(bare) else _opens_syllable(o.weights), used)
        for o in options[i - 1]
    ]
    options[i] = [Option(())]


def _grafted(
    words: tuple[WordToken, ...], options: list[Option], i: int, rule: LicenseDecl | None
) -> list[Option]:
    bare = strip_marks(words[i].surface)
    if rule is None or not bare or bare[-1] in VOWELS_AND_HE:
        return []
    if words[i + 1].surface[:1] not in rule.initial_letters:
        return []
    used = LicenseUsed(rule.kind, i, _last_letter(words[i]))
    result: list[Option] = []
    for option in options:
        *head, last = option.weights or (X,)
        if last == L:
            result.append(_with(option, (*head, S), used, optional=rule.optional))
        elif last == S:
            result.append(_with(option, tuple(head), used, optional=rule.optional))
    return result


def _weakened(
    words: tuple[WordToken, ...], options: list[Option], i: int, rule: LicenseDecl | None
) -> list[Option]:
    bare = strip_marks(words[i].surface)
    if rule is None or bare[-1:] not in rule.final_letters:
        return []
    if words[i + 1].surface in rule.blocked_before:
        return []
    used = LicenseUsed(rule.kind, i, _last_letter(words[i]))
    return [
        _with(o, (*o.weights[:-1], X), used, optional=rule.optional)
        for o in options
        if o.weights[-1:] == (L,)
    ]


def shortened_final(word: WordToken, i: int, rules: LicenseRules) -> LicenseUsed | None:
    """The license behind a flexible word-final vowel that was scanned short."""
    letters = strip_weightless(strip_marks(word.surface))
    if word.surface[-1:] in DIACRITICS:
        return None  # an izafat syllable is short by nature
    for kind in (LicenseKind.ISQAT_E_HARF, LicenseKind.HE_E_MUKHTAFI):
        rule = rules.get(kind)
        if rule is not None and letters[-1:] in rule.final_letters:
            return LicenseUsed(kind, i, _last_letter(word))
    return None
