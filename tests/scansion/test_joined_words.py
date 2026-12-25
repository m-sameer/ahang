"""Words written together, as the user ruled on them on 2026-12-25 (LEGACY_SPEC C-45, C-46)."""

from __future__ import annotations

from pathlib import Path

import pytest

from aruuz.core import ScoringConfig, legacy_glyph_to_weight
from aruuz.scansion.compose import ScansionStack, build_stack

CONFIG = ScoringConfig()


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(Path(__file__).resolve().parents[2] / "data")


def w(code: str) -> tuple[int, ...]:
    return tuple(map(legacy_glyph_to_weight, code))


def readings(stack: ScansionStack, text: str, at: int = 0) -> list[tuple[int, ...]]:
    found = stack.engine.scan(text, CONFIG).readings[at]
    return [found.weights, *found.alternatives]


@pytest.mark.parametrize(
    ("word", "code"),
    [
        ("خودگیر", "==-"),
        ("خودگر", "=="),
        ("خوددار", "==-"),
        ("خوشحال", "==-"),
        ("سرخوش", "=="),
        ("سرخوشِ", "=="),
        ("خودفزائی", "=-=x"),
    ],
)
def test_the_waw_of_khud_and_khush_is_silent_in_longer_words(
    stack: ScansionStack, word: str, code: str
) -> None:
    assert readings(stack, word)[0] == w(code)


@pytest.mark.parametrize("word", ["خودی", "خودوں"])
def test_an_ending_in_a_vowel_opens_the_syllable_of_khud(stack: ScansionStack, word: str) -> None:
    assert w("-x") in readings(stack, word)


@pytest.mark.parametrize("after", ["برگِ", "کارِ", "پائی", "ساماں"])
def test_sar_o_written_as_one_word(stack: ScansionStack, after: str) -> None:
    assert readings(stack, f"سرو {after}") == [w("-x")]


@pytest.mark.parametrize("text", ["سرو", "سرو قد", "سرو و سمن"])
def test_the_cypress_keeps_its_weight(stack: ScansionStack, text: str) -> None:
    assert readings(stack, text) == [w("=-")]


@pytest.mark.parametrize(
    ("word", "code"),
    [
        ("رومۃُالکُبریٰ", "=-==x"),
        ("تُحفۃالعراقَین", "=-=-==-"),
        ("لاالٰہ", "x-=x"),
        ("لااِلہ", "x-=x"),
        ("باتمیز", "=-=-"),
        ("بندوبست", "=-=-"),
    ],
)
def test_arabic_phrases_and_compounds_by_their_parts(
    stack: ScansionStack, word: str, code: str
) -> None:
    assert w(code) in readings(stack, word)


@pytest.mark.parametrize("word", ["خوں\u200cگشتہ", "خوں\u200cچکاں", "جہاں\u200cدار"])
def test_a_word_is_never_cut_beside_its_half_space(stack: ScansionStack, word: str) -> None:
    line = stack.engine.scan(word, CONFIG).line
    assert [each.surface for each in line.words] == [word.replace("\u200c", "")]


@pytest.mark.parametrize(
    "line",
    [
        "ہو اگر خودنِگر و خودگر و خودگیر خودی",
        "تماشا، سرخوشِ غفلت ہے با وصفِ حضورِ دل",
        "نہ سرو برگِ ستائش، نہ دماغِ نفریں",
        "(شاعری سے نہیں مجھے سروکار)",
        "توڑ اس کا رومۃُالکُبریٰ کے ایوانوں میں دیکھ",
        "ترے بدن میں اگر سوزِ ’لاالٰہ‘ نہیں",
        "جو بے شعور ہوں یوں باتمیز بن بیٹھیں",
        "شہِ گل نے کیا جب بندوبستِ گلشن آرائی",
        "خموشی میں نہاں، خوں\u200cگشتہ لاکھوں آرزوئیں ہیں",
    ],
)
def test_the_lines_scan(stack: ScansionStack, line: str) -> None:
    assert stack.engine.scan(line, CONFIG).dominant is not None


@pytest.mark.parametrize("word", ["قومیت", "غیریت", "اصلیت", "کیفیت", "دہریت"])
def test_an_abstract_noun_has_its_ye_double_or_not(stack: ScansionStack, word: str) -> None:
    assert {w("==="), w("=-=")} <= set(readings(stack, word))


@pytest.mark.parametrize("word", ["شکایت", "عنایت", "اذیت", "مشیت"])
def test_other_words_in_yat_keep_their_weight(stack: ScansionStack, word: str) -> None:
    assert readings(stack, word) == [w("-==")]


def test_a_tashdid_leaves_only_the_double_ye(stack: ScansionStack) -> None:
    assert readings(stack, "قومیّت") == [w("===")]


@pytest.mark.parametrize(
    "line",
    [
        "نہیں کچھ سُبحۂ و زُنّار کے پھندے میں گیرائی",
        "ربط ہو جاتا ہے دل کو نالۀ و فریاد سے",
        "کہ \"آج بزم میں کچھ فتنۂ و فساد نہیں\"",
        "کہ ہوں ایک جُنیّدی و اردشیری",
        "خصوصیت نہیں کچھ اس میں اے کلیم تری",
    ],
)
def test_the_lines_of_the_fourth_review_scan(stack: ScansionStack, line: str) -> None:
    assert stack.engine.scan(line, CONFIG).dominant is not None


def test_a_hamza_on_a_ye_is_no_slip(stack: ScansionStack) -> None:
    line = "بزمِ یاس، آں سوئے پیدائیٔ و اخفا رنگیں"
    assert stack.engine.scan(line, CONFIG).dominant is not None
