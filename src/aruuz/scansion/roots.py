"""Words as a root and an ending: پیاسی, پیاسا and پیاسوں from پیاس.

An ending in a vowel takes the last consonant of the root with it, so the weights of a
form follow from those of its root.  What a root may do depends on where it comes from,
so there is a decomposer for each origin, :class:`.indic.Indic` and
:class:`.persian.Persian`.  Both work in two ways:

* ``forms`` has every form of the roots that their YAML file declares;
* :meth:`Decomposer.derived` takes a word apart that no dictionary has, and reads it
  from the word it is a form of.  It does so only for the endings and shapes of root
  where, counted over the lexicon, that is right more often than the spelling rules
  (LEGACY_SPEC C-49).

:meth:`Decomposer.analyses` shows every way to take a word apart, up to two layers deep
(بےوفائی is بے, وفا and ئی), with all its readings (C-50).
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Final, Self

from pydantic import BaseModel, ConfigDict, model_validator

from aruuz.core import (
    WEIGHT_FLEX,
    WEIGHT_LONG,
    WEIGHT_SHORT,
    Lexicon,
    LexiconEntry,
    legacy_glyph_to_weight,
)

from .corrections import Status
from .letters import ALIF, ALIF_MADD, HE, NOON, VOWELS_AND_HE, strip_marks, strip_weightless
from .syllables import Weights

S: Final = WEIGHT_SHORT
L: Final = WEIGHT_LONG
X: Final = WEIGHT_FLEX

_SHORTEST_ROOT: Final = 3
_MOST_LAYERS: Final = 2
_GHUNNA: Final = "ں"
_IYAN: Final = "یاں"
_BARI_YE: Final = "ے"
_PLURALS: Final = ("وں", "یں")
_VOWEL_ENDINGS: Final = (_IYAN, *_PLURALS, ALIF, _BARI_YE, "ی", "و")  # longest first
_NOT_LAST_IN_ROOT: Final = VOWELS_AND_HE | {ALIF_MADD, _GHUNNA}


class Data(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Origin(Data):
    """Which words of the dictionary are of one origin."""

    languages: frozenset[str]
    letters: frozenset[str]  # one of these tells the origin where no language is given
    unknown: bool = False  # so does having neither a language nor such a letter

    def has(self, entry: LexiconEntry) -> bool:
        if entry.language:
            return entry.language in self.languages
        return self.unknown or not self.letters.isdisjoint(entry.surface)


class Family(Data):
    """A root whose forms the dictionary has wrong, or not with every reading."""

    root: str
    weights: tuple[str, ...]
    forms: tuple[str, ...]  # names of lists of endings
    doubled: bool = False
    may_keep_vowel: bool = False
    status: Status

    @model_validator(mode="after")
    def _check(self) -> Self:
        if strip_marks(self.root) != self.root or self.root[-1:] in _NOT_LAST_IN_ROOT:
            raise ValueError(f"{self.root}: give the bare root, up to its last consonant")
        if not self.weights or any(not w or set(w) - set("=-") for w in self.weights):
            raise ValueError(f"{self.root}: bad weights {self.weights}")
        return self


@dataclass(frozen=True)
class Analysis:
    """A word as a stem on record and what is joined to it."""

    stem: str
    readings: tuple[Weights, ...]  # every one that the stem allows
    usual: Weights  # the one to scan with; empty if the spelling rules read it better
    prefixes: tuple[str, ...] = ()  # as written, from the right
    suffixes: tuple[str, ...] = ()
    is_sure: bool = True  # goes before the guess from the spelling, and not behind it


class Join(Data):
    """An ending on a stem in a vowel or a silent ہ, whose last syllable it changes."""

    ending: str
    after: frozenset[str]  # the last letter of the stem
    weights: str  # of that syllable and the ending
    drops: bool = False  # the last letter is not written: پردوں from پردہ
    closes: bool = False  # گلیوں is gal-yoN: the letter closes the one short syllable before it
    behind: bool = False  # the guess from the spelling is right more often

    @model_validator(mode="after")
    def _check(self) -> Self:
        if not self.after or not self.weights or set(self.weights) - set("=-x"):
            raise ValueError(f"{self.ending}: bad letters or weights")
        return self


class Affixes(Data):
    """Parts that make a new word of a known one, with their weights."""

    before: Mapping[str, str]
    after: Mapping[str, str]
    # these begin with a vowel, which takes the last consonant of the word
    after_opened: Mapping[str, str]
    # those of ``before`` that are not looked for before an alif, where they are seldom
    # one (بابا), and words that only look as if they had one
    not_before_alif: frozenset[str] = frozenset()
    not_prefixed: frozenset[str] = frozenset()
    # those of ``before`` that the guess from the spelling reads as well
    behind: frozenset[str] = frozenset()

    @model_validator(mode="after")
    def _check(self) -> Self:
        for kind in (self.before, self.after, self.after_opened):
            for affix, code in kind.items():
                if strip_marks(affix) != affix or not code or set(code) - set("=-x"):
                    raise ValueError(f"{affix}: bad affix or weights {code!r}")
        return self


class RootRules(Data):
    """What ``indic.yaml`` and ``persian.yaml`` have in common."""

    origin: Origin
    vowel_kept_before: frozenset[str]
    affixes: Affixes
    joins: tuple[Join, ...]
    endings: Mapping[str, tuple[str, ...]]
    families: tuple[Family, ...]

    @model_validator(mode="after")
    def _check_families(self) -> Self:
        roots = [family.root for family in self.families]
        if len(roots) != len(set(roots)):
            raise ValueError("a root is listed twice")
        for family in self.families:
            if unknown := set(family.forms) - set(self.endings):
                raise ValueError(f"{family.root}: unknown forms {sorted(unknown)}")
        return self


def _weights(code: str) -> Weights:
    return tuple(map(legacy_glyph_to_weight, code))


def _longest_first(affixes: Mapping[str, str]) -> list[tuple[str, str]]:
    return sorted(affixes.items(), key=lambda affix: -len(affix[0]))


def is_long_enough(root: str) -> bool:
    """Short words look alike.  ھ is no letter of its own: پھرے is no form of پھرّا."""
    return len(strip_weightless(root)) >= _SHORTEST_ROOT


def with_ending(
    root: Weights, ending: str, *, doubled: bool = False, keeps_vowel: bool = False
) -> tuple[Weights, ...]:
    """The weights of a root with an ending."""
    if ending not in _VOWEL_ENDINGS:  # a consonant opens it: اٹھ|نا
        return ((*root, X),)
    *head, last = root
    if last == S:  # پیاس, =-: pyaa-sii
        found = [(*head, X)]
    elif root == (S, L) and not keeps_vowel:  # سمجھ: sam-jhaa, the second vowel is lost
        found = [(L, X)]
    else:  # اٹھ: u-The, and uTh-The where the consonant is doubled
        found = [(*head, S, X), *([(*head, L, X)] if doubled else ())]
    if ending == _IYAN:  # the ی opens one more: بزرگیاں, bu-zur-gi-yaa
        found = [(*f[:-1], S, X) for f in found]
    return tuple(found)


def family_forms(rules: RootRules) -> Mapping[str, tuple[Weights, ...]]:
    """Every form of the approved families, with its readings."""
    found: dict[str, tuple[Weights, ...]] = {}
    for family in rules.families:
        if family.status is not Status.APPROVED:
            continue
        roots = [_weights(code) for code in family.weights]
        for ending in (e for name in family.forms for e in rules.endings[name]):
            readings = (
                reading
                for weights in roots
                for keeps in ((False, True) if family.may_keep_vowel else (False,))
                for reading in with_ending(
                    weights, ending, doubled=family.doubled, keeps_vowel=keeps
                )
            )
            found[family.root + ending] = tuple(dict.fromkeys(readings))
    return MappingProxyType(found)


class Decomposer[Rules: RootRules]:
    """The roots of one origin."""

    def __init__(self, rules: Rules) -> None:
        self.rules: Final = rules
        self.forms: Final = MappingProxyType(self._declared())

    def _declared(self) -> dict[str, tuple[Weights, ...]]:
        return dict(family_forms(self.rules))

    def derived(self, word: str, lexicon: Lexicon) -> Weights:
        """An unknown word as a form of a known one of this origin; empty if it is no
        such form, or one that the spelling rules read better.

        Only the usual reading of the root: with the others, ناامیدی as ===x, one more
        broken line passed.  A root that needs them is declared."""
        found = self._analyses(word, lexicon)
        return next((a.usual for a in found if a.usual and a.is_sure), ())

    def supposed(self, word: str, lexicon: Lexicon) -> Weights:
        """The same by an affix that the spelling rules read better, for a place behind
        their guess: رسوائی."""
        found = self._analyses(word, lexicon)
        return next((a.usual for a in found if a.usual and not a.is_sure), ())

    def analyses(self, word: str, lexicon: Lexicon) -> tuple[Analysis, ...]:
        """Every way to take a word apart, the likeliest first, with every reading.

        More than is scanned with: that is ``derived`` and ``supposed``."""
        return tuple(dict.fromkeys(self._analyses(word, lexicon)))

    def _analyses(self, word: str, lexicon: Lexicon) -> Iterator[Analysis]:
        if word.endswith(_GHUNNA) and lexicon.lookup(word[:-1] + NOON):
            return  # مجنوں is مجنون, no plural
        yield from self._derivations(word, lexicon, _MOST_LAYERS)

    def _derivations(self, word: str, lexicon: Lexicon, layers: int) -> Iterator[Analysis]:
        if word.endswith(_BARI_YE):  # مشورے as مشورہ; but پرے is no form of پرہ
            stem = word.removesuffix(_BARI_YE)
            for last in (HE, ALIF) if is_long_enough(stem) else ():
                for base in self._known(stem + last, lexicon, layers):
                    yield from _suffixed(base, _BARI_YE, _with_free_end(stem + last, base))
        for ending in _VOWEL_ENDINGS:
            root = word.removesuffix(ending)
            if root == word or not is_long_enough(root) or root[-1] in _NOT_LAST_IN_ROOT:
                continue
            for base in self._known(root, lexicon, layers):
                # what may lose its vowel is not sure, and is left to the spelling rules
                sure = [
                    reading
                    for weights in base.readings
                    if self._is_sure(weights, ending)
                    for reading in with_ending(weights, ending, keeps_vowel=True)
                ]
                every = (
                    reading
                    for weights in base.readings
                    for keeps in (True, False)
                    for reading in with_ending(weights, ending, keeps_vowel=keeps)
                )
                yield from _suffixed(base, ending, (*sure, *every), usual=sure)
        yield from self._joined(word, lexicon, layers)
        yield from self._with_prefix(word, lexicon, layers)
        yield from self._with_suffix(word, lexicon, layers)

    def _joined(self, word: str, lexicon: Lexicon, layers: int) -> Iterator[Analysis]:
        """تمناؤں, پردوں and دیوانگی, from تمنا, پردہ and دیوانہ."""
        for join in self.rules.joins:
            rest = word.removesuffix(join.ending)
            if rest == word:
                continue
            stems = [rest + last for last in sorted(join.after)] if join.drops else [rest]
            for stem in stems:
                if stem[-1:] not in join.after:
                    continue
                for base in self._known(stem, lexicon, layers):
                    readings = [
                        reading
                        for free in _with_free_end(stem, base)
                        for reading in (
                            *([(L, X)] if join.closes and free == (S, X) else ()),
                            (*free[:-1], *_weights(join.weights)),
                        )
                    ]
                    yield from _suffixed(base, join.ending, readings, behind=join.behind)

    def _with_suffix(self, word: str, lexicon: Lexicon, layers: int) -> Iterator[Analysis]:
        """جہاندار and خطرات, from جہان and خطر.  The affixes in the YAML are those that
        are right more often than the spelling rules are."""
        affixes = self.rules.affixes
        for suffix, code in _longest_first(affixes.after):
            stem = word.removesuffix(suffix)
            for base in self._known(stem, lexicon, layers) if stem != word else ():
                yield from _suffixed(base, suffix, [(*r, *_weights(code)) for r in base.readings])
        for suffix, code in _longest_first(affixes.after_opened):
            stem = word.removesuffix(suffix)
            if stem == word or stem[-1:] in _NOT_LAST_IN_ROOT:
                continue
            for base in self._known(stem, lexicon, layers):
                opened = (with_ending(r, ALIF, keeps_vowel=True)[0][:-1] for r in base.readings)
                yield from _suffixed(base, suffix, [(*r, *_weights(code)) for r in opened])

    def _with_prefix(self, word: str, lexicon: Lexicon, layers: int) -> Iterator[Analysis]:
        """بحکم and بیدرد, with حکم and without درد."""
        affixes = self.rules.affixes
        for prefix, code in _longest_first(affixes.before):
            root = word.removeprefix(prefix)
            if root == word or word in affixes.not_prefixed:
                continue
            if root.startswith(ALIF) and prefix in affixes.not_before_alif:
                continue
            for base in self._known(root, lexicon, layers):
                lead = _weights(code)
                yield Analysis(
                    base.stem,
                    tuple((*lead, *r) for r in base.readings),
                    (*lead, *base.usual) if base.usual else (),
                    (prefix, *base.prefixes),
                    base.suffixes,
                    # what follows a prefix is a word, so an ending on it is no chance
                    prefix not in affixes.behind,
                )

    def _known(self, word: str, lexicon: Lexicon, layers: int) -> Iterator[Analysis]:
        """A word on record as it stands, or else taken apart in the layers that are left."""
        if not is_long_enough(word):
            return
        if entry := lexicon.lookup(word):
            if self.rules.origin.has(entry):
                yield Analysis(word, entry.readings, entry.readings[0])
        elif layers > 1:
            yield from self._derivations(word, lexicon, layers - 1)

    def like(self, word: str, lexicon: Lexicon) -> tuple[Weights, ...]:
        """The readings of a word of this origin with its last vowel free.  Not of one
        whose last ہ is sounded."""
        entry = lexicon.lookup(word)
        if entry is None or not self.rules.origin.has(entry):
            return ()
        return _with_free_end(word, Analysis(word, entry.readings, entry.readings[0]))

    def _is_sure(self, root: Weights, ending: str) -> bool:
        if len(root) < 2 or root[-1] == S:
            return len(root) > 1
        # سڑکوں loses the last vowel of its root, نفسوں may, the longer کارکنوں does not
        short = root == (S, L) and ending in _PLURALS
        return root[-1] == L and ending in self.rules.vowel_kept_before and not short


def _with_free_end(word: str, base: Analysis) -> tuple[Weights, ...]:
    """The readings of a word in a vowel or a silent ہ, its last syllable free."""
    ends = (X,) if word.endswith(HE) else (X, L)
    free = ((*r[:-1], X) for r in base.readings if len(r) > 1 and r[-1] in ends)
    return tuple(dict.fromkeys(free))


def _suffixed(
    base: Analysis,
    suffix: str,
    readings: Iterable[Weights],
    *,
    usual: Iterable[Weights] | None = None,
    behind: bool = False,
) -> Iterator[Analysis]:
    """The base with one more suffix, unless no reading of it allows that."""
    if found := tuple(dict.fromkeys(readings)):
        yield Analysis(
            base.stem,
            found,
            next(iter(found if usual is None else usual), ()) if base.usual else (),
            base.prefixes,
            (*base.suffixes, suffix),
            base.is_sure and (not behind or bool(base.prefixes)),
        )
