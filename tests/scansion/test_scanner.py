"""WordScanner: lexicon first, then compounds, then spelling rules."""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from aruuz.core import LexiconEntry, ReadingSource, WordReading, WordScanner
from aruuz.scansion.normalizer import UrduNormalizer
from aruuz.scansion.scanner import UrduWordScanner
from aruuz.scansion.spelling import medial_ghunna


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
    assert (r.weights, r.source) == ((1, 0), ReadingSource.HEURISTIC)


def test_two_long_known_words_written_together_are_read_as_two() -> None:
    lexicon = FakeLexicon(دوستدار=((2, 1, 2, 1),), گلستان=((1, 2, 1), (2, 2, 1)))
    (r,) = read("دوستدارگلستان", lexicon)
    assert r.source is ReadingSource.COMPOUND_SPLIT
    assert r.weights == (2, 1, 2, 1, 1, 2, 1)
    assert r.alternatives[0] == (2, 1, 2, 1, 2, 2, 1)


def test_a_split_with_a_short_half_only_follows_the_spelling() -> None:
    # بیچ + اری is a false cut; the word is bē-chā-rī.
    (r,) = read("بیچاری", FakeLexicon(بیچ=((2, 1),), اری=((1, 2),)))
    assert r.source is ReadingSource.HEURISTIC
    assert r.weights == (2, 2, 0)
    assert (2, 1, 1, 2) in r.alternatives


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
    assert (2, 1, 0) in r.alternatives


@pytest.mark.parametrize(
    ("word", "weights"), [("رنگت", (2, 2)), ("جوانی", (1, 2, 0)), ("کھینَچے", (2, 1, 0))]
)
def test_other_noons_are_counted(word: str, weights: tuple[int, ...]) -> None:
    (r,) = read(word, FakeLexicon())
    assert r.weights == weights


def test_ye_with_hamza_after_a_known_word_is_its_izafat() -> None:
    # The dictionary knows the doubled nun that تمنائے does not show.
    (r,) = read("تمنائے", FakeLexicon(تمنا=((1, 2, 0),)))
    assert r.weights == (1, 2, 2, 0)
    # A stem in waw may also shorten: pah-lu-e.
    (r,) = read("پہلوئے", FakeLexicon(پہلو=((2, 0),)))
    assert r.weights == (2, 2, 0)
    assert r.alternatives[0] == (2, 1, 0)


@pytest.mark.parametrize(
    ("word", "regular", "ghunna"),
    [
        ("سنواریں", (2, 2, 0), (1, 2, 0)),  # sa;N-vaa-re;N
        ("گنوایا", (2, 2, 0), (1, 2, 0)),  # ga;N-vaa-yaa
        ("بھنوروں", (1, 2, 0), (2, 0)),  # bha;Nv-ro;N
        ("پھنستا", (1, 2, 0), (2, 0)),  # pha;Ns-taa
    ],
)
def test_an_unknown_word_may_nasalize_its_first_short_vowel(
    word: str, regular: tuple[int, ...], ghunna: tuple[int, ...]
) -> None:
    (r,) = read(word, FakeLexicon())
    assert r.weights == regular
    assert ghunna in r.alternatives


@pytest.mark.parametrize("word", ["انگار", "انوار", "انسان", "منانا", "کنارہ", "جنت", "ہنوز"])
def test_no_medial_ghunna_after_alif_or_before_other_letters(word: str) -> None:
    assert medial_ghunna(word) is None


def test_a_known_word_keeps_exactly_its_readings() -> None:
    (r,) = read("سنبل", FakeLexicon(سنبل=((2, 2),)))
    assert (r.weights, r.alternatives) == ((2, 2), ())


def test_a_marked_ghunna_is_never_counted() -> None:
    (r,) = read("گَن٘وار", FakeLexicon())
    assert (r.weights, r.alternatives) == ((1, 2, 1), ())


def test_a_half_space_cuts_a_compound_even_with_a_short_half() -> None:
    lexicon = FakeLexicon(پری=((1, 0),), وش=((2,),))
    (r,) = read("پری\u200cوش", lexicon)
    assert (r.weights, r.source) == ((1, 0, 2), ReadingSource.COMPOUND_SPLIT)


def test_a_word_on_record_is_not_cut_by_its_half_space() -> None:
    lexicon = FakeLexicon(میخانہ=((2, 2, 0),), می=((0,),), خانہ=((2, 0),))
    (r,) = read("می\u200cخانہ", lexicon)
    assert (r.weights, r.source) == ((2, 2, 0), ReadingSource.LEXICON)


@pytest.mark.parametrize("text", ["\u200cمیں", "میں\u200c"])
def test_a_half_space_at_the_edge_of_a_word_is_nothing(text: str) -> None:
    lexicon = FakeLexicon(میں=((0,),))
    assert read(text, lexicon) == read("میں", lexicon)
