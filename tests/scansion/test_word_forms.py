"""Old spellings and word formation, as the user ruled (docs/reviews, 2026-12-25)."""

from __future__ import annotations

from pathlib import Path

import pytest

from aruuz.core import ReadingSource, legacy_glyph_to_weight
from aruuz.scansion.compose import ScansionStack, build_stack
from aruuz.scansion.normalizer import UrduNormalizer


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(Path(__file__).resolve().parents[2] / "data")


def readings(stack: ScansionStack, word: str) -> list[tuple[int, ...]]:
    (r,) = stack.scanner.read(UrduNormalizer().normalize(word), stack.lexicon)
    return [r.weights, *r.alternatives]


def w(code: str) -> tuple[int, ...]:
    return tuple(legacy_glyph_to_weight(c) for c in code)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("صداے", "صدائے"),
        ("راے", "رائے"),
        ("بوے", "بوئے"),
        ("بازوے", "بازوئے"),
        ("تنگناے", "تنگنائے"),
        ("میء", "مئے"),
        ("مٔے", "مئے"),
    ],
)
def test_a_bare_ye_is_read_as_hamza_and_ye(stack: ScansionStack, old: str, new: str) -> None:
    assert readings(stack, new)[0] in readings(stack, old)


@pytest.mark.parametrize(("word", "code"), [("کہوے", "=x"), ("توے", "-x")])
def test_an_urdu_word_in_we_keeps_its_own_reading_first(
    stack: ScansionStack, word: str, code: str
) -> None:
    assert readings(stack, word)[0] == w(code)


@pytest.mark.parametrize("word", ["جاوے", "دیوے", "جلوے"])
def test_an_urdu_ending_in_we_is_not_an_izafat(stack: ScansionStack, word: str) -> None:
    assert readings(stack, word) == [w("=x")]


def test_a_khari_zabar_before_the_hamza_is_the_alif_of_the_word(stack: ScansionStack) -> None:
    assert readings(stack, "دعوٰئے")[0] == w("==x")


@pytest.mark.parametrize(("word", "code"), [("اعضاء", "=x"), ("ضیاء", "-="), ("بناء", "-=")])
def test_a_final_hamza_after_alif_is_silent(stack: ScansionStack, word: str, code: str) -> None:
    assert readings(stack, word)[0] == w(code)


@pytest.mark.parametrize(
    ("word", "code"), [("غمخواری", "==x"), ("شیرخوار", "=-=-"), ("کمخواب", "==-")]
)
def test_the_waw_of_khwa_is_silent_inside_a_word(
    stack: ScansionStack, word: str, code: str
) -> None:
    assert w(code) in readings(stack, word)
    assert all(len(r) <= len(code) for r in readings(stack, word))


def test_a_waw_after_a_jazm_is_spoken(stack: ScansionStack) -> None:
    assert readings(stack, "اِخْوان")[0] == w("==-")


def test_allah_after_an_unknown_word(stack: ScansionStack) -> None:
    assert set(readings(stack, "استغفراللہ")) >= {w("==-=="), w("==-==-")}


@pytest.mark.parametrize(
    ("word", "source"),
    [
        ("دل", ReadingSource.LEXICON),
        ("صداے", ReadingSource.OLD_SPELLING),
        ("تمنائے", ReadingSource.IZAFAT_FORM),
        ("پری\u200cپیکر", ReadingSource.HALF_SPACE),
        ("امّید", ReadingSource.MARKS),
        ("مُرَکَّب", ReadingSource.LEXICON),  # its marks agree with the dictionary
        ("ربّانی", ReadingSource.HEURISTIC),  # no dictionary reading to overrule
    ],
)
def test_a_reading_says_where_it_comes_from(
    stack: ScansionStack, word: str, source: ReadingSource
) -> None:
    (r,) = stack.scanner.read(UrduNormalizer().normalize(word), stack.lexicon)
    assert r.source is source
