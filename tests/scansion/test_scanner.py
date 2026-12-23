"""WordScanner: lexicon first, then compounds, then spelling rules."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from aruuz.core import LexiconEntry, ReadingSource, WordReading, WordScanner
from aruuz.scansion.normalizer import UrduNormalizer
from aruuz.scansion.scanner import UrduWordScanner
from aruuz.scansion.syllables import weigh_word


class FakeLexicon:
    def __init__(self, **words: tuple[tuple[int, ...], ...]) -> None:
        self.words = words

    def lookup(self, surface: str) -> LexiconEntry | None:
        found = self.words.get(surface)
        return LexiconEntry(surface, surface, found) if found else None

    def query_by_weights(self, weights: Sequence[int]) -> tuple[LexiconEntry, ...]:
        return ()


def read(text: str, lexicon: FakeLexicon) -> tuple[WordReading, ...]:
    return UrduWordScanner().read(UrduNormalizer().normalize(text), lexicon)


def test_implements_the_port() -> None:
    assert isinstance(UrduWordScanner(), WordScanner)


def test_lexicon_readings_come_first_and_in_order() -> None:
    (r,) = read("عمر", FakeLexicon(عمر=((2, 1), (1, 2))))
    assert (r.weights, r.alternatives, r.source) == ((2, 1), ((1, 2),), ReadingSource.LEXICON)


def test_unknown_word_is_weighed_by_spelling() -> None:
    (r,) = read("وفا", FakeLexicon())
    assert (r.weights, r.source) == ((1, 2), ReadingSource.HEURISTIC)


def test_long_unknown_word_splits_into_two_known_words() -> None:
    lexicon = FakeLexicon(خوش=((2,),), گلستان=((1, 2, 1), (2, 2, 1)))
    (r,) = read("خوشگلستان", lexicon)
    assert r.source is ReadingSource.COMPOUND_SPLIT
    assert r.weights == (2, 1, 2, 1)
    assert r.alternatives[0] == (2, 2, 2, 1)


def test_doubtful_split_keeps_the_spelling_reading() -> None:
    # بیچ + اری is a false cut; the word is bē-chā-rī.
    (r,) = read("بیچاری", FakeLexicon(بیچ=((2, 1),), اری=((1, 2),)))
    assert r.weights == (2, 1, 1, 2)
    assert r.alternatives == (weigh_word("بیچاری"),)


def test_one_reading_per_word_in_order() -> None:
    readings = read("وفا کیا ہے", FakeLexicon())
    assert [r.word_index for r in readings] == [0, 1, 2]


@pytest.mark.parametrize("text", ["123", "abc ھ"])
def test_text_without_urdu_weight_still_yields_a_reading(text: str) -> None:
    assert all(r.weights for r in read(text, FakeLexicon()))


@pytest.mark.parametrize(
    ("word", "nasal"),
    [("کھینچے", (2, 0)), ("کھینچا", (2, 0)), ("پھانسی", (2, 0)), ("سانس", (2, 1))],
)
def test_noon_after_a_long_vowel_is_not_counted(word: str, nasal: tuple[int, ...]) -> None:
    (r,) = read(word, FakeLexicon())
    assert len(r.weights) == len(nasal)
    assert all(a == b or 0 in (a, b) for a, b in zip(r.weights, nasal, strict=True))


def test_a_noon_that_may_be_a_full_consonant_stays_as_an_alternative() -> None:
    (r,) = read("خانگی", FakeLexicon())  # khaa-na-gii, not a nasalized khaa;N-gii
    assert r.alternatives == ((2, 1, 2),)


@pytest.mark.parametrize("word", ["رنگت", "جوانی", "کھینَچے"])
def test_other_noons_are_counted(word: str) -> None:
    (r,) = read(word, FakeLexicon())
    assert (r.weights, r.alternatives) == (weigh_word(word), ())
