"""Persian in Urdu verse: the forms of its verbs, which no dictionary lists, and the
short words that lose their vowel before آ.

The stems and endings are declared in ``persian.yaml`` with their vowels, so the
weights of every form follow from its spelling and are not guessed.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from itertools import product
from pathlib import Path
from types import MappingProxyType
from typing import Final, Self

from pydantic import BaseModel, ConfigDict, model_validator

from aruuz.core import WEIGHT_LONG, WEIGHT_SHORT, Lexicon

from .letters import ALIF, ALIF_MADD, SHORT_VOWEL_MARKS, VOWELS, cut_after, strip_marks
from .marks import fits
from .meter_data import load_yaml
from .spelling import marked_weights
from .syllables import Weights

L: Final = WEIGHT_LONG
S: Final = WEIGHT_SHORT
_GLIDES: Final = frozenset("وی")
_ANY_CONSONANT: Final = "ب"
_SAR_O: Final = "سرو"


class _Data(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Stem(_Data):
    word: str
    said: str

    @model_validator(mode="after")
    def _check(self) -> Self:
        if strip_marks(self.word) != self.word or not self.said:
            raise ValueError(f"{self.word}: give the bare word, and how it is said")
        return self


class Verb(_Data):
    past: Stem
    present: Stem


class VerbEndings(_Data):
    past: tuple[str, ...]
    present: tuple[str, ...]


class PersianRules(_Data):
    verbs: tuple[Verb, ...]
    verb_endings: VerbEndings
    verb_prefixes: tuple[str, ...]
    contractions: frozenset[str]
    heard_at_end: frozenset[str]
    silent_waw: frozenset[str]
    sar_o_before: frozenset[str]


def load_persian(data_dir: Path) -> PersianRules:
    return load_yaml(data_dir / "persian.yaml", PersianRules)


@dataclass(frozen=True)
class Persian:
    """The rules, and every form of the verbs by its bare spelling."""

    rules: PersianRules
    verb_forms: Mapping[str, tuple[Weights, ...]] = field(init=False)

    def __post_init__(self) -> None:
        forms: dict[str, dict[Weights, None]] = {}
        for word, said in _conjugated(self.rules):
            forms.setdefault(word, {}).update(dict.fromkeys(_spoken(marked_weights(said))))
        found = {word: tuple(readings) for word, readings in forms.items()}
        object.__setattr__(self, "verb_forms", MappingProxyType(found))

    def homographs(self, lexicon: Lexicon) -> Mapping[str, tuple[Weights, ...]]:
        """Verb forms that are spelled as another word on record (پرم, param or parm)."""
        found: dict[str, tuple[Weights, ...]] = {}
        for word, readings in self.verb_forms.items():
            if (entry := lexicon.lookup(word)) is None:
                continue
            new = [r for r in readings if not any(fits(r, known) for known in entry.readings)]
            if new:
                found[word] = tuple(new)
        return found

    def after_contraction(self, word: str) -> str:
        """The آباداں of کآباداں; empty if the word is none such."""
        bare = strip_marks(word)
        if bare[:1] in self.rules.contractions and bare[1:2] == ALIF_MADD:
            return word[word.index(ALIF_MADD) :]
        return ""


    def is_sar_o(self, word: str, following: str) -> bool:
        return word == _SAR_O and strip_marks(following) in self.rules.sar_o_before

    def beside_silent_waw(self, word: str) -> tuple[str, str]:
        """The خود and گیر of خودگیر, the سر and خوش of سرخوش; empty if neither is in it.

        Not before a vowel, which takes the last consonant with it (خودی, khu-dii).
        """
        bare = strip_marks(word)
        for known in self.rules.silent_waw:
            rest = bare.removeprefix(known)
            if rest != bare and len(rest) > 1 and rest[0] not in VOWELS:
                return cut_after(word, len(known))
            if bare.endswith(known) and len(bare) > len(known) + 1:
                return cut_after(word, len(bare) - len(known))
        return "", ""


def _spoken(weights: Weights) -> tuple[Weights, ...]:
    """A form as it is measured: یافت counts one of its two closing consonants, and of
    two short vowels one may fall silent (بشکن is bi-shi-kan or bish-kan)."""
    if weights[-3:] == (L, S, S):
        weights = weights[:-1]
    at = next((i for i in range(len(weights) - 1) if weights[i : i + 2] == (S, S)), None)
    if at is None or at + 2 == len(weights):
        return (weights,)
    return (weights, (*weights[:at], L, *weights[at + 2 :]))


def _before(ending: str, stem: str) -> str:
    """The stem, its last ye or waw as the consonant it is before a short vowel
    (گوی, go-yam): any other consonant weighs the same."""
    if ending[:1] in SHORT_VOWEL_MARKS and stem[-1] in _GLIDES:
        return stem[:-1] + _ANY_CONSONANT
    return stem


def _conjugated(rules: PersianRules) -> Iterator[tuple[str, str]]:
    """Every form, bare and with its vowels."""
    for verb in rules.verbs:
        for stem, endings in (
            (verb.past, rules.verb_endings.past),
            (verb.present, rules.verb_endings.present),
        ):
            opens = stem.word[0] in (ALIF, ALIF_MADD)
            for prefix, ending in product(("",) if opens else ("", *rules.verb_prefixes), endings):
                yield (
                    strip_marks(prefix + stem.word + ending),
                    prefix + _before(ending, stem.said) + ending,
                )
