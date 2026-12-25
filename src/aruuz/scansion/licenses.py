"""Licenses as pure functions from readings to per-word options.

The legacy engine rewrote word codes in place and had to guard against
running twice (C-5).  Here every call starts from the scanner's readings, so
there is nothing to guard.  Conditions come from ``data/licenses.yaml``.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import pairwise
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

from .article import ARTICLE, ArticleRules
from .letters import (
    DIACRITICS,
    HAMZA_ABOVE,
    HE,
    IZAFAT_MARKS,
    PESH,
    SHADD,
    VOWELS_AND_HE,
    ZABAR,
    ZER,
    final_marks,
    strip_marks,
    strip_weightless,
)
from .marks import fits, has_telling_marks, marked_readings
from .meter_data import MeterDataError, load_yaml
from .spelling import medial_ghunna
from .syllables import Weights, opens_syllable

S: Final = WEIGHT_SHORT
L: Final = WEIGHT_LONG
X: Final = WEIGHT_FLEX

_ON_RECORD: Final = frozenset({ReadingSource.LEXICON, ReadingSource.MARKS})
_IN_PARTS: Final = frozenset({ReadingSource.COMPOUND_SPLIT, ReadingSource.HALF_SPACE})
_WAW: Final = "و"
_NOT_PERSIAN: Final = frozenset("ٹڈڑھں")
_SHORTEST_WITH_IZAFAT: Final = 3
_CLEAR_VOWELS: Final = frozenset("ایےہ")
_LONG_VOWELS: Final = frozenset("اویے")
# Endings such as پائے, جاؤ and پاؤں: a hamza that opens a last, vowel-only syllable.
_HAMZA_SYLLABLES: Final = ("ئے", "ؤ", "ؤں")


class LicenseDecl(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    kind: LicenseKind
    urdu: str
    description: str
    optional: bool = False
    initial_letters: frozenset[str] = frozenset()
    final_letters: frozenset[str] = frozenset()
    blocked_before: frozenset[str] = frozenset()
    words: frozenset[str] = frozenset()  # the only words it applies to
    never: frozenset[str] = frozenset()  # words it does not apply to
    rarely: frozenset[str] = frozenset()  # words it applies to only within a known meter
    glides: frozenset[str] = frozenset()  # words in y or w that count as a consonant
    article: ArticleRules | None = None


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
    # The two halves of ال absorption.  One needs the other: the matcher lets a
    # joined word follow only an option that joins, and nothing else follow that.
    joins_next: bool = False
    is_joined: bool = False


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
            if reading.source not in _ON_RECORD:
                options[i] = _nasalized(words[i], i, options[i])
    al = rules.get(LicenseKind.AL_PREFIX_ABSORPTION)
    # The scanner marks a word with the article as made of two parts.
    has_article = [
        r.source in _IN_PARTS and w.surface.startswith(ARTICLE)
        for w, r in zip(words, readings, strict=True)
    ]
    in_lexicon = [
        r.source in _ON_RECORD or article
        for r, article in zip(readings, has_article, strict=True)
    ]
    if (ishba := rules.get(LicenseKind.ISHBA)) is not None:
        for i, word in enumerate(words):
            if word.surface in ishba.words:
                options[i].append(_lengthened(word, i, options[i][0]))

    # The order is the legacy one (LEGACY_SPEC §8): later rules see the result
    # of earlier ones.
    for i in range(len(words) - 1):
        if al is not None and al.article is not None:
            _absorb_article(words, options, i, al.article, sure=has_article[i + 1])
    for i, word in enumerate(words):
        following = words[i + 1].surface if i + 1 < len(words) else ""
        if _is_izafat(word.surface, following, rules.get(LicenseKind.IZAFAT)):
            joining = [o for o in options[i] if o.joins_next]
            plain = [o for o in options[i] if not o.joins_next]
            izafat = _izafat(word, i, plain, in_lexicon[i])
            if joining:  # in باذنِ اللہ the zer is first of all the Arabic case ending
                izafat = [replace(o, is_alternative=True) for o in izafat]
            options[i] = [*joining, *izafat]
    for i in range(1, len(words)):
        joins = any(o.joins_next for o in options[i])  # و الشمس is Arabic
        atf = rules.get(LicenseKind.WAW_E_ATF)
        if atf is None or words[i].surface != _WAW or joins:
            continue
        following = strip_marks(words[i + 1].surface) if i + 1 < len(words) else ""
        if following not in atf.blocked_before:
            _atf(words, options, i, rules.get(LicenseKind.WORD_GRAFTING))
    for i in range(len(words) - 1):
        plain = [o for o in options[i] if not o.joins_next]
        extra = [
            *_grafted(words, plain, i, rules.get(LicenseKind.WORD_GRAFTING)),
            *_weakened(words, plain, i, rules.get(LicenseKind.FINAL_VOWEL_WEAKENING)),
        ]
        options[i].extend(extra)
    for i in range(1, len(words)):
        split = words[i - 1].span.end == words[i].span.start
        if split and LicenseKind.NASAL_CODA_SPLIT in rules:
            used = LicenseUsed(LicenseKind.NASAL_CODA_SPLIT, i, words[i].span)
            options[i] = [_with(o, o.weights, used) for o in options[i]]
    if words:
        options[-1].extend(_uncounted_hamza(words[-1], options[-1]))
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
    seen: dict[tuple[Weights, bool, bool], Option] = {}
    for option in options:
        seen.setdefault((option.weights, option.joins_next, option.is_joined), option)
    return tuple(seen.values())


def _last_letter(word: WordToken) -> CharSpan:
    """Raw span of the word's final character (letter or izafat mark)."""
    return CharSpan(word.span.end - 1, word.span.end)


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


def _lengthened(word: WordToken, i: int, option: Option) -> Option:
    """کہ or نہ with its short vowel drawn out: rare, so only an alternative."""
    used = LicenseUsed(LicenseKind.ISHBA, i, _last_letter(word))
    long = (*option.weights[:-1], L)
    return replace(_with(option, long, used, optional=True), is_alternative=True)


def _absorb_article(
    words: tuple[WordToken, ...],
    options: list[list[Option]],
    i: int,
    article: ArticleRules,
    *,
    sure: bool,
) -> None:
    """Offer the joined reading of two words beside the plain one."""
    word, following = words[i], words[i + 1]
    if not following.surface.startswith(ARTICLE):
        return
    # A written zabar or pesh says so by itself (the legacy condition).
    marked = word.surface[-1:] in (ZABAR, PESH)
    if not marked and not (sure and article.can_join(word.surface)):
        return
    start = following.span.start
    used = LicenseUsed(LicenseKind.AL_PREFIX_ABSORPTION, i, CharSpan(start, start + len(ARTICLE)))
    joining = [
        replace(_with(o, article.join(word.surface, o.weights), used), joins_next=True)
        for o in options[i]
        if o.weights and not o.licenses
    ]
    joined = [
        replace(o, weights=o.weights[1:], is_joined=True)
        for o in options[i + 1]
        if o.weights[:1] == (L,)
    ]
    if joining and joined:  # first, so that they win where both weigh the same (رب الناس)
        options[i] = [*joining, *options[i]]
        options[i + 1] = [*joined, *options[i + 1]]


def has_izafat(surface: str) -> bool:
    return surface[-1:] in IZAFAT_MARKS or ZER in final_marks(surface)


def _is_izafat(word: str, following: str, rule: LicenseDecl | None) -> bool:
    """Whether the word has an izafat, and not a mark that slipped in where none can
    be.  A hamza on a ye is left alone: پایٔ is how some write پائی."""
    if rule is None or not has_izafat(word):
        return False
    on_a_ye = word[-1:] == HAMZA_ABOVE and strip_marks(word)[-1:] == "ی"
    return on_a_ye or strip_marks(following) not in rule.blocked_before


def rare_options(
    line: NormalizedLine,
    readings: tuple[WordReading, ...],
    options: Sequence[tuple[Option, ...]],
    rules: LicenseRules,
) -> Iterator[tuple[tuple[Option, ...], ...]]:
    """The options again, each time with one word read as it rarely is: with an
    izafat that is not written, or with a short vowel that is nearly always long
    (اے)."""
    yield from _with_unwritten_izafat(line, readings, options, rules)
    rule = rules.get(LicenseKind.FINAL_VOWEL_WEAKENING)
    if rule is None:
        return
    for i, word in enumerate(line.words):
        if strip_marks(word.surface) not in rule.rarely:
            continue
        used = LicenseUsed(rule.kind, i, _last_letter(word))
        short = tuple(
            _with(o, (*o.weights[:-1], S), used, optional=True)
            for o in options[i]
            if o.weights[-1:] == (L,)
        )
        yield (*options[:i], short, *options[i + 1 :])


def rare_words(
    line: NormalizedLine,
    options: Sequence[tuple[Option, ...]],
    rare: Mapping[str, tuple[Weights, ...]],
    homographs: Mapping[str, tuple[Weights, ...]],
) -> Iterator[tuple[tuple[Option, ...], ...]]:
    """The options again, each time with one word taken as the rarer of two that
    are spelled alike (بہ).  That is another word, not a license.  A word is taken
    for one of the ``homographs`` only if it has marks, and they allow it (پَرم)."""
    for i, word in enumerate(line.words):
        if found := rare.get(word.surface) or _as_marked(word.surface, homographs):
            other = tuple(Option(weights, is_alternative=True) for weights in found)
            yield (*options[:i], other, *options[i + 1 :])


def _as_marked(
    word: str, homographs: Mapping[str, tuple[Weights, ...]]
) -> tuple[Weights, ...]:
    """The homographs that the marks of a word leave open; none if it has no marks."""
    found = homographs.get(strip_marks(word), ()) if has_telling_marks(word) else ()
    allowed = marked_readings(word) if found else ()
    return tuple(r for r in found if any(fits(r, a) for a in allowed))


def _with_unwritten_izafat(
    line: NormalizedLine,
    readings: tuple[WordReading, ...],
    options: Sequence[tuple[Option, ...]],
    rules: LicenseRules,
) -> Iterator[tuple[tuple[Option, ...], ...]]:
    """The options again, each time with an izafat on one more word that could
    carry one the printer left out."""
    rule = rules.get(LicenseKind.IZAFAT)
    if rule is None:
        return
    words = line.words
    for i, (word, following) in enumerate(pairwise(words)):
        letters = strip_marks(word.surface)
        if (
            readings[i].source not in _ON_RECORD
            or word.surface[-1:] in DIACRITICS
            or len(letters) < _SHORTEST_WITH_IZAFAT
            or not _NOT_PERSIAN.isdisjoint(letters)
            or letters[-1] in VOWELS_AND_HE
            or following.surface == _WAW
        ):
            continue
        plain = [Option(readings[i].weights)]
        extra = [replace(o, optional_licenses=1) for o in _izafat(word, i, plain, True)]
        yield (*options[:i], tuple(extra), *options[i + 1 :])


def _izafat(word: WordToken, i: int, options: list[Option], in_lexicon: bool) -> list[Option]:
    bare = strip_marks(word.surface)
    used = LicenseUsed(LicenseKind.IZAFAT, i, _last_letter(word))
    result: list[Option] = []
    for option in options:
        weights = option.weights
        if SHADD in final_marks(word.surface) and weights[-1:] == (L,):
            tashdid = LicenseUsed(LicenseKind.TASHDID, i, _last_letter(word))
            result.append(_with(_with(option, weights, tashdid), (*weights, X), used))
            continue
        if in_lexicon and len(bare) == 2:
            readings = [(X, X)]
        elif bare[-1:] == HE and word.surface[-1] != ZER and weights[-1:] == (S,):
            readings = [(*weights, X)]  # سلسلۂ: the silent he keeps its short
        elif in_lexicon and bare[-1:] == _WAW and weights[-1:] != (S,):
            # A long waw takes ئے instead, so this one is a consonant (par-ta-ve).
            readings = [opens_syllable(weights), (*weights[:-1], L, X)]
        elif in_lexicon and bare[-1:] == "ا" and weights[-1:] != (S,):
            readings = [(*weights[:-1], L, X)]
        elif in_lexicon and bare[-1:] == "ی" and weights[-1:] != (S,):
            readings = [opens_syllable(weights), (*weights, X)]
        else:
            readings = [opens_syllable(weights)]
        result.extend(_with(option, r, used) for r in readings)
    return result


def _two_consonants(bare: str) -> bool:
    return len(bare) == 2 and _CLEAR_VOWELS.isdisjoint(bare)


def _atf(
    words: tuple[WordToken, ...], options: list[list[Option]], i: int, grafting: LicenseDecl | None
) -> None:
    surface = words[i - 1].surface
    bare = strip_marks(surface)
    if not bare:
        return
    is_glide = grafting is not None and not grafting.glides.isdisjoint((bare, surface))
    used = LicenseUsed(LicenseKind.WAW_E_ATF, i, words[i].span)
    options[i - 1] = [
        replace(_with(o, weights, used), is_alternative=o.is_alternative or n > 0)
        for o in options[i - 1]
        for n, weights in enumerate(_with_waw(bare, o.weights, is_glide=is_glide))
    ]
    options[i] = [Option(())]


def _with_waw(bare: str, weights: Weights, *, is_glide: bool) -> tuple[Weights, ...]:
    """A word and the waw after it, the usual reading first.

    After a final vowel the waw is a syllable of its own, or it turns the vowel
    into a consonant and joins it: سیمابی و is sii-maa-bii-o or sii-maa-bi-yo.
    An alif can only do the first.
    """
    if _two_consonants(bare):
        return ((X, X),)
    if bare[-1] not in _LONG_VOWELS or is_glide or weights[-1:] in ((), (S,)):
        return (opens_syllable(weights),)
    head = weights[:-1]
    if bare[-1] == "ا":
        return ((*head, L, X),)
    if bare[-1] == "ے" and bare[-2:-1] in ("ا", "و"):  # ہاے is haay
        return ((*head, X),)
    apart, joined = (*head, L, X), (*head, S, X)
    return (apart, joined) if bare[-1] == "ی" else (joined, apart)


def _uncounted_hamza(word: WordToken, options: list[Option]) -> list[Option]:
    """پاؤں at the end of a line as =-: its hamza syllable may be the extra short
    that a line can end in."""
    if not strip_marks(word.surface).endswith(_HAMZA_SYLLABLES):
        return []
    return [
        replace(o, weights=(*o.weights[:-1], S), optional_licenses=o.optional_licenses + 1)
        for o in options
        if o.weights[-2:] == (L, X)
    ]


def _grafted(
    words: tuple[WordToken, ...], options: list[Option], i: int, rule: LicenseDecl | None
) -> list[Option]:
    bare = strip_marks(words[i].surface)
    if rule is None or not bare:
        return []
    # The y of مے is a consonant.  A word that is also read with a plain vowel
    # (رو, نے) counts only with its zabar written.
    is_glide = not rule.glides.isdisjoint((bare, words[i].surface))
    # The he of نگاہ is sounded; after a consonant it may be silent (جلوہ).
    is_sounded_he = words[i].surface[-1] == HE and bare[-2:-1] in {*_LONG_VOWELS, "آ"}
    if bare[-1] in VOWELS_AND_HE and not is_glide and not is_sounded_he:
        return []
    if words[i + 1].surface[:1] not in rule.initial_letters:
        return []
    used = LicenseUsed(rule.kind, i, _last_letter(words[i]))
    result: list[Option] = []
    for option in options:
        *head, last = option.weights or (X,)
        if last == L or is_glide:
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
    if words[i + 1].surface in rule.blocked_before or bare in rule.never:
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
