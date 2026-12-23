"""Orthography → weights: general syllable rules only (C-6: no word hacks)."""

from __future__ import annotations

import pytest

from aruuz.core import legacy_glyph_to_weight
from aruuz.scansion.syllables import weigh_dictionary_word, weigh_word


def w(code: str) -> tuple[int, ...]:
    return tuple(legacy_glyph_to_weight(c) for c in code)


@pytest.mark.parametrize(
    ("word", "code"),
    [
        ("و", "-"),
        ("آ", "="),
        ("دل", "="),
        ("کا", "x"),  # word-final vowel: flexible
        ("خوں", "x"),  # noon ghunna carries no weight
        ("پھر", "="),  # nor does do-chashmi he
        ("آپ", "=-"),
        ("کام", "=-"),
        ("وفا", "-="),
        ("وہی", "-="),
        ("توڑ", "=-"),
        ("عُمْر", "=-"),  # jazm on the 2nd letter closes the syllable
        ("نَظَر", "-="),
        ("آتی", "=="),
        ("ہوتی", "=="),
        ("ہنوز", "-=-"),
        ("آسماں", "=-="),
        ("چاہیے", "=-="),
        ("روکیے", "=-="),  # same shape as چاہیے, no exception needed
        ("نوائے", "-=x"),
        ("پریشاں", "-=="),
        ("انسان", "==-"),
    ],
)
def test_word_weights(word: str, code: str) -> None:
    assert weigh_word(word) == w(code)


@pytest.mark.parametrize(
    ("word", "taqti", "language", "code"),
    [
        ("عمر", "عُمْر", "", "=-"),
        ("غزل", "غَزَل", "عربی", "-="),
        ("اجالا", "اُجا + لا", "", "-=x"),  # indigenous final vowel: flexible
        ("دنیا", "دُن + یا", "عربی", "x="),  # Arabic final vowel stays long
        ("کا", "کا", "", "x"),
        ("قافیہ", "قا + فِیَہ", "فارسی", "x-x"),
    ],
)
def test_dictionary_weights(word: str, taqti: str, language: str, code: str) -> None:
    assert weigh_dictionary_word(word, taqti, language) == w(code)


@pytest.mark.parametrize("word", ["", "ھ", "\u0650", "123"])
def test_text_without_weight_is_empty(word: str) -> None:
    assert weigh_word(word) == ()
