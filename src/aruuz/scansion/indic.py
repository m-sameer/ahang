"""Indic in Urdu verse: the forms of its nouns and verbs, from their roots.

The counterpart of :mod:`.persian`, with its rules in ``indic.yaml``.  Only words that
came from Sanskrit, Prakrit and their daughters: a Persian or Arabic root keeps vowels
that an Indic one drops.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

from aruuz.core import Lexicon

from .meter_data import load_yaml
from .roots import Decomposer, RootRules, is_long_enough
from .syllables import Weights


class IndicRules(RootRules):
    infinitive: str
    like_infinitive: tuple[str, ...]


def load_indic(data_dir: Path) -> IndicRules:
    return load_yaml(data_dir / "indic.yaml", IndicRules)


class Indic(Decomposer[IndicRules]):
    """The rules, and every form of the declared roots by its bare spelling."""

    def _derivations(self, word: str, lexicon: Lexicon) -> Iterator[tuple[Weights, ...]]:
        """Also جانتے as جاننا, whose noon is a consonant of its own."""
        for ending in self.rules.like_infinitive:
            stem = word.removesuffix(ending)
            if stem != word and is_long_enough(stem):
                yield self.like(stem + self.rules.infinitive, lexicon)
        yield from super()._derivations(word, lexicon)
