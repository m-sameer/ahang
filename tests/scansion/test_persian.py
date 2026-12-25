"""Persian words in Urdu verse, as the user ruled on them on 2026-12-25."""

from __future__ import annotations

from pathlib import Path

import pytest

from aruuz.core import ScoringConfig, legacy_glyph_to_weight
from aruuz.scansion.compose import ScansionStack, build_stack
from aruuz.scansion.persian import Persian, load_persian

DATA = Path(__file__).resolve().parents[2] / "data"
CONFIG = ScoringConfig()


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(DATA)


@pytest.fixture(scope="module")
def persian() -> Persian:
    return Persian(load_persian(DATA))


def w(code: str) -> tuple[int, ...]:
    return tuple(map(legacy_glyph_to_weight, code))


def readings(stack: ScansionStack, word: str) -> list[tuple[int, ...]]:
    (found,) = stack.engine.scan(word, CONFIG).readings
    return [found.weights, *found.alternatives]


@pytest.mark.parametrize(
    ("form", "code"),
    [
        ("گذشتند", "-==-"),
        ("گفتند", "==-"),
        ("کنند", "-=-"),
        ("پرم", "-="),
        ("شود", "-="),
        ("گوید", "=="),
        ("نمایند", "-==-"),
        ("روند", "-=-"),
        ("شنود", "-=-"),  # the noun of گفت و شنود
        ("شنود", "--="),  # sha-na-vad
        ("خورم", "-="),  # khu-ram: the waw is silent
        ("خواہد", "=="),
        ("یافت", "=-"),  # one of the two closing consonants counts
    ],
)
def test_a_verb_is_conjugated_from_its_stem(persian: Persian, form: str, code: str) -> None:
    assert w(code) in persian.verb_forms[form]


def test_one_of_two_short_vowels_may_fall_silent(persian: Persian) -> None:
    assert persian.verb_forms["بشکن"] == (w("--="), w("=="))


def test_a_form_on_record_as_another_word_is_not_offered_unmarked(stack: ScansionStack) -> None:
    line = "اگر یک سرِ مُوے برتر {}"
    meter = "mutaqarib_musamman_mahzuf"
    for word, fits in (("پَرم", True), ("پرم", False)):
        result = stack.engine.scan(line.format(word), CONFIG)
        found = stack.matcher.within_meter(result.line, result.readings, meter, CONFIG)
        assert (found is not None) is fits


def test_kaf_and_ze_merge_into_a_word_in_long_alif(stack: ScansionStack) -> None:
    assert w("==x") in readings(stack, "کآباداں")
    assert readings(stack, "مآل")[0] == w("-=-")  # but the meem of مآل has its vowel


def test_the_enclitic_st_is_one_short(stack: ScansionStack) -> None:
    assert readings(stack, "ست") == [w("-"), w("=")]


def test_wa_gar_is_no_conjunction(stack: ScansionStack) -> None:
    result = stack.engine.scan("گویم مشکل و گر نگویم مشکل", CONFIG)
    assert result.dominant is not None
    assert result.dominant.word_weights[1:4] == (w("=="), w("-"), w("="))


@pytest.mark.parametrize(("word", "code"), [
    ("اِنَّ", "=x"), ("حقُ", "=x"), ("رَفَعْنَالَکَ", "-==-x"), ("لَاغَالِبَ", "==-x"),
])
def test_the_last_vowel_of_some_arabic_words_may_be_heard(
    stack: ScansionStack, word: str, code: str
) -> None:
    found = readings(stack, word)
    assert w(code) in found
    assert found[0] != w(code)


def test_no_other_last_vowel_is_heard(stack: ScansionStack) -> None:
    """As a rule it let more broken lines pass, and many such marks are misprints."""
    assert w("-=x") not in readings(stack, "کتابُ")
    assert readings(stack, "پرُ") == readings(stack, "پر")
