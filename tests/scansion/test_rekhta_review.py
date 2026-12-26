"""What the lines of Rekhta that did not scan had in common (LEGACY_SPEC C-47, C-48)."""

from __future__ import annotations

from pathlib import Path

import pytest

from aruuz.core import ScoringConfig, legacy_glyph_to_weight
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


def meters(stack: ScansionStack, line: str) -> set[str]:
    result = stack.engine.scan(line, ScoringConfig())
    return {c.meter.slug for c in result.candidates if not c.divergences}


@pytest.mark.parametrize(
    ("word", "codes"),
    [
        ("تھکن", ["-="]),
        ("بہلا", ["=x"]),
        ("دھنک", ["-="]),
        ("دکانوں", ["-=x", "==x"]),
        ("نگراں", ["--x", "=x"]),
        ("زخود", ["-="]),
        ("انگڑائی", ["==x"]),
        ("مہنگائی", ["==x"]),
        ("بندھ", ["="]),
        ("سنورتی", ["-=x"]),
        ("چپے", ["=x"]),
    ],
)
def test_words_the_dictionary_had_wrong_or_not_at_all(
    stack: ScansionStack, word: str, codes: list[str]
) -> None:
    assert readings(stack, word) == [w(c) for c in codes]


@pytest.mark.parametrize(
    ("word", "code"),
    [
        ("امیدیں", "==x"),
        ("اٹھیں", "=x"),
        ("رکھوں", "=x"),
        ("پیالے", "=x"),
        ("پیاروں", "=x"),
    ],
)
def test_the_second_reading_of_a_word_is_known_in_its_other_forms(
    stack: ScansionStack, word: str, code: str
) -> None:
    assert w(code) in readings(stack, word)


@pytest.mark.parametrize("word", ["سڑکوں", "سڑکیں"])
def test_an_indic_word_loses_its_middle_vowel_before_a_plural(
    stack: ScansionStack, word: str
) -> None:
    assert readings(stack, word) == [w("=x")]


@pytest.mark.parametrize("word", ["نفسوں", "نسبوں", "شکنیں"])
def test_a_persian_one_may_lose_it(stack: ScansionStack, word: str) -> None:
    """--x in ہم نفسوں, =x in speech."""
    assert readings(stack, word) == [w("--x"), w("=x")]


@pytest.mark.parametrize(
    ("word", "codes"),
    [("آنسوؤں", ["=-x", "==x"]), ("پہلوؤں", ["x-x", "x=x"]), ("روؤں", ["=x"]), ("ہوؤں", ["-x"])],
)
def test_the_waw_before_a_plural_is_short(
    stack: ScansionStack, word: str, codes: list[str]
) -> None:
    assert readings(stack, word) == [w(c) for c in codes]


@pytest.mark.parametrize(("word", "code"), [("مشورے", "=-x"), ("کلکتے", "==x")])
def test_a_form_in_ye_is_measured_like_its_word_in_he(
    stack: ScansionStack, word: str, code: str
) -> None:
    assert readings(stack, word)[0] == w(code)


def test_a_word_in_on_is_no_form_of_one_in_he(stack: ScansionStack) -> None:
    assert readings(stack, "مضموں") == [w("=x")]  # not of مضمہ


@pytest.mark.parametrize(("word", "code"), [("خبری", "--x"), ("سخنی", "--x"), ("سمجھی", "=x")])
def test_the_ye_of_an_abstract_noun_keeps_the_vowels_of_its_word(
    stack: ScansionStack, word: str, code: str
) -> None:
    assert readings(stack, word)[0] == w(code)


@pytest.mark.parametrize("word", ["پرافشاں", "پر\u200cافشاں"])
def test_an_alif_inside_a_compound_may_take_the_letter_before_it(
    stack: ScansionStack, word: str
) -> None:
    assert w("-==") in readings(stack, word)
    assert w("===") in readings(stack, word)


@pytest.mark.parametrize(
    ("other", "usual"),
    [
        ("چاہیئے", "چاہیے"),
        ("چاہئیے", "چاہیے"),
        ("کیجیئے", "کیجیے"),
        ("دیئے", "دیے"),
        ("جاۓ", "جائے"),
        ("آۓ", "آئے"),
        ("گۓ", "گئے"),
    ],
)
def test_another_spelling_of_a_word_has_its_readings(
    stack: ScansionStack, other: str, usual: str
) -> None:
    assert readings(stack, other) == readings(stack, usual)


@pytest.mark.parametrize(
    ("word", "codes"),
    [("شہہ", ["=", "-x"]), ("گہہ", ["=", "-x"]), ("نگہہ", ["-x", "--x"])],
)
def test_two_he_may_stand_for_an_izafat(
    stack: ScansionStack, word: str, codes: list[str]
) -> None:
    assert readings(stack, word) == [w(code) for code in codes]


def test_a_line_with_such_an_izafat_scans(stack: ScansionStack) -> None:
    line = "لیکن اس جلوہ گہہ ناز سے اٹھتا بھی نہیں"
    assert "ramal_musamman_makhbun_mahzuf" in meters(stack, line)


def test_an_arabic_plural_is_no_compound(stack: ScansionStack) -> None:
    assert w("-==") not in readings(stack, "کرامات")


def test_bah_with_two_he_is_the_verb(stack: ScansionStack) -> None:
    assert readings(stack, "بہہ") == [w("=")]  # not the preposition بہ


def test_an_ending_of_its_own_is_left_alone(stack: ScansionStack) -> None:
    assert readings(stack, "جائیے")[0] == w("=-x")


@pytest.mark.parametrize(
    ("line", "meter"),
    [
        ("ترے آنسوؤں نے بُجھایا اسے!", "mutaqarib_musamman_mahzuf"),
        ("شبنم کے آنسوؤں پر کلیوں کا مُسکرانا", "mudari_musamman_akhrab"),
        ("ہلاکِ بے خبری نغمۂ وجود و عدم", "mujtathth_musamman_makhbun_mahzuf"),
        ("جو پھول مری خاک سے نکلا نگراں تھا", "hazaj_musamman_akhrab_makfuf_mahzuf"),
        ("تیر بھی سینۂ بسمل سے پَرافشاں نکلا", "ramal_musamman_makhbun_mahzuf"),
        ("تری بربادیوں کے مشورے ہیں آسمانوں میں", "hazaj_musamman_salim"),
        # a rule for پرافشاں must not touch a word with an article in it
        ("وہی فطرتِ اسَداللّہی، وہی مرحبی، وہی عنتری", "kamil_musamman_salim"),
    ],
)
def test_lines_that_these_words_kept_from_their_meter(
    stack: ScansionStack, line: str, meter: str
) -> None:
    assert meter in meters(stack, line)


def test_a_doubled_line_scans(stack: ScansionStack) -> None:
    """Two misras of the single meter are one of the doubled."""
    line = "دلِ ناداں تجھے ہوا کیا ہے آخر اس درد کی دوا کیا ہے"
    assert "khafif_musaddas_makhbun_mahzuf_mudaaf" in meters(stack, line)


def test_the_hindi_meter_of_28_beats_is_for_poems(stack: ScansionStack) -> None:
    """It fits so much that a line alone, or one astray in a poem, says nothing."""
    slug = "hindi_mutaqarib_chahardah_rukni"
    poem = [
        "جب تک دل میں دم ہے تب تک ہم کو تم سے ملنا",
        "اب تک دل میں غم ہے پھر بھی ہم کو تم سے ملنا",
    ]
    for result in stack.engine.scan_lines(poem, ScoringConfig()):
        assert result.dominant is not None
        assert result.dominant.meter.slug == slug
    assert slug not in meters(stack, poem[0])
    ghazal = [
        "ہزاروں خواہشیں ایسی کہ ہر خواہش پہ دم نکلے",
        "بہت نکلے مرے ارمان لیکن پھر بھی کم نکلے",
        poem[0],
    ]
    last = stack.engine.scan_lines(ghazal, ScoringConfig())[-1]
    assert last.dominant is None
