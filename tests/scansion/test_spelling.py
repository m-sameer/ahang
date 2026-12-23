"""Weights of words that no dictionary has: from spelling alone, or from marks."""

from __future__ import annotations

import pytest

from aruuz.core import legacy_glyph_to_weight
from aruuz.scansion.spelling import marked_weights, spelling_readings


def w(code: str) -> tuple[int, ...]:
    return tuple(legacy_glyph_to_weight(c) for c in code)


@pytest.mark.parametrize(
    ("word", "code"),
    [
        ("گشتہ", "=x"),  # a final he is flexible
        ("دادہ", "=x"),
        ("ہمہ", "-x"),
        ("رسوائی", "==x"),
        ("آرائی", "==x"),
        ("آزمائی", "=-=x"),
        ("آرزوئے", "=-=x"),
        ("آجائے", "==x"),
        ("پریشانی", "-==x"),
        ("سمجھتے", "-=x"),  # a stem of three consonants before a verb ending
        ("کھلتا", "=x"),
        ("سلطاں", "=x"),  # noon ghunna: the word ends in its vowel
        ("امتحاں", "=-x"),
        ("درمیاں", "=-x"),
        ("پرویں", "=x"),
        ("پرویز", "==-"),
        ("خواری", "=x"),  # waw-e-ma'dula
        ("لاالہ", "=-x"),
        ("اصلیت", "==="),
        ("کھینچے", "=x"),  # this noon only nasalizes
    ],
)
def test_likeliest_reading(word: str, code: str) -> None:
    assert spelling_readings(word)[0] == w(code)


@pytest.mark.parametrize(
    ("word", "code"),
    [("سمجھتے", "=-x"), ("قلندری", "-=-x"), ("گذشت", "-=-"), ("ہست", "=-"), ("شکستن", "-==")],
)
def test_spelling_that_can_be_cut_twice_offers_both(word: str, code: str) -> None:
    assert w(code) in spelling_readings(word)[1:]


@pytest.mark.parametrize(
    ("word", "code"),
    [
        ("غَرِیبوں", "-=x"),
        ("ہَنْگاموں", "==x"),
        ("آسْتِینوں", "=-=x"),
        ("سِلْسِلَہ", "=-x"),
        ("مُؤَذِّن", "-=="),
        ("تَوَجُّہ", "-=="),
        ("پَیرَو", "=x"),
        ("اَوندھ", "=-"),  # this noon only nasalizes, marked or not
        ("اَونْدھ", "=-"),
        ("غَزَل", "-="),
        ("فِکْر", "=-"),
    ],
)
def test_marks_decide_the_cut(word: str, code: str) -> None:
    assert marked_weights(word) == w(code)


def test_text_without_letters_has_no_readings() -> None:
    assert spelling_readings("123") == ()


@pytest.mark.parametrize(
    ("word", "weights"),
    [
        ("دارُالشِّفا", (2, 2, 1, 0)),
        ("بِالضَّرُور", (2, 1, 2, 1)),
        ("اُولُوالْعَزْم", (2, 2, 2, 1)),
        ("سَوالْنامَہ", (1, 2, 1, 2, 0)),  # no article: the waw is a consonant
    ],
)
def test_the_silent_letters_of_the_article(word: str, weights: tuple[int, ...]) -> None:
    assert marked_weights(word) == weights
