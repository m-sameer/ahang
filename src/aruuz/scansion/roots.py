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
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from itertools import chain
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
        if word.endswith(_GHUNNA) and lexicon.lookup(word[:-1] + NOON):
            return ()  # مجنوں is مجنون, no plural
        return next(chain.from_iterable(self._derivations(word, lexicon)), ())

    def _derivations(self, word: str, lexicon: Lexicon) -> Iterator[tuple[Weights, ...]]:
        if word.endswith(_BARI_YE):  # مشورے as مشورہ; but پرے is no form of پرہ
            stem = word.removesuffix(_BARI_YE)
            for last in (HE, ALIF) if is_long_enough(stem) else ():
                yield self.like(stem + last, lexicon)
        for ending in _VOWEL_ENDINGS:
            root = word.removesuffix(ending)
            if root == word or not is_long_enough(root) or root[-1] in _NOT_LAST_IN_ROOT:
                continue
            if known := self._readings(root, lexicon):
                yield tuple(
                    dict.fromkeys(
                        reading
                        for weights in known
                        if self._is_sure(weights, ending)
                        # what may lose its vowel was not sure
                        for reading in with_ending(weights, ending, keeps_vowel=True)
                    )
                )
        yield from self._with_affix(word, lexicon)

    def _with_affix(self, word: str, lexicon: Lexicon) -> Iterator[tuple[Weights, ...]]:
        """ناشناس, جہاندار and خطرات, from شناس, جہان and خطر.  The affixes in the YAML
        are those that are right more often than the spelling rules are."""
        affixes = self.rules.affixes
        yield from self._with_prefix(word, lexicon)
        for suffix, code in _longest_first(affixes.after):
            if word.endswith(suffix):
                known = self._readings(word.removesuffix(suffix), lexicon)
                yield tuple((*r, *_weights(code)) for r in known)
        for suffix, code in _longest_first(affixes.after_opened):
            stem = word.removesuffix(suffix)
            if stem == word or stem[-1:] in _NOT_LAST_IN_ROOT:
                continue
            opened = (
                with_ending(r, ALIF, keeps_vowel=True)[0][:-1]
                for r in self._readings(stem, lexicon)
            )
            yield tuple((*r, *_weights(code)) for r in opened)

    def _with_prefix(self, word: str, lexicon: Lexicon) -> Iterator[tuple[Weights, ...]]:
        """بحکم and بیدرد, with حکم and without درد."""
        affixes = self.rules.affixes
        for prefix, code in _longest_first(affixes.before):
            root = word.removeprefix(prefix)
            if root == word or word in affixes.not_prefixed:
                continue
            if root.startswith(ALIF) and prefix in affixes.not_before_alif:
                continue
            yield tuple((*_weights(code), *r) for r in self._readings(root, lexicon))

    def _readings(self, root: str, lexicon: Lexicon) -> tuple[Weights, ...]:
        """Of a word on record, or of one with a prefix, so that بیدردی is read as بیدرد is."""
        if not is_long_enough(root):
            return ()
        if entry := lexicon.lookup(root):
            return entry.readings if self.rules.origin.has(entry) else ()
        return next(filter(None, self._with_prefix(root, lexicon)), ())

    def like(self, word: str, lexicon: Lexicon) -> tuple[Weights, ...]:
        """The readings of a word of this origin with its last vowel free.  Not of one
        whose last ہ is sounded."""
        entry = lexicon.lookup(word)
        if entry is None or not self.rules.origin.has(entry):
            return ()
        ends = (X,) if word.endswith(HE) else (X, L)
        free = ((*r[:-1], X) for r in entry.readings if len(r) > 1 and r[-1] in ends)
        return tuple(dict.fromkeys(free))

    def _is_sure(self, root: Weights, ending: str) -> bool:
        if len(root) < 2 or root[-1] == S:
            return len(root) > 1
        # سڑکوں loses the last vowel of its root, نفسوں may, the longer کارکنوں does not
        short = root == (S, L) and ending in _PLURALS
        return root[-1] == L and ending in self.rules.vowel_kept_before and not short
