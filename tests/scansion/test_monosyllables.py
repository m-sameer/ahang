"""Words of one syllable: flexible, long, or short by nature."""

from __future__ import annotations

from pathlib import Path

import pytest

from aruuz.core import LicenseKind, ScoringConfig
from aruuz.scansion.compose import ScansionStack, build_stack
from aruuz.scansion.licenses import Option, load_license_rules, word_options

DATA = Path(__file__).resolve().parents[2] / "data"
CONFIG = ScoringConfig()
FLEXIBLE = "وہ یہ تو جو میں کا کے کی کو سے نے سا سی بھی ہی یوں دو ہے ہیں ہو ہوں تھا تھی تھے تھیں"
LONG = "تا گو یا جا رو مے طے پے ضو آ اے واں یاں ہاں ماں جاں خوں خود خوش کیوں تیوں"
CLOSED = "کچھ دکھ سکھ بھر پھر گھر رکھ چکھ پھل کھل"


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(DATA)


def readings(stack: ScansionStack, word: str) -> tuple[tuple[int, ...], ...]:
    (reading,) = stack.engine.scan(word, CONFIG).readings
    return (reading.weights, *reading.alternatives)


def options(stack: ScansionStack, text: str) -> tuple[Option, ...]:
    """Options of the first word."""
    result = stack.engine.scan(text, CONFIG)
    return word_options(result.line, result.readings, load_license_rules(DATA))[0]


@pytest.mark.parametrize("word", FLEXIBLE.split())
def test_flexible(stack: ScansionStack, word: str) -> None:
    assert readings(stack, word) == ((0,),)


def test_so_is_flexible_first(stack: ScansionStack) -> None:
    assert readings(stack, "سو")[0] == (0,)


@pytest.mark.parametrize("word", [*LONG.split(), *CLOSED.split()])
def test_long(stack: ScansionStack, word: str) -> None:
    assert readings(stack, word) == ((2,),)


@pytest.mark.parametrize("word", LONG.split())
def test_long_ones_are_not_shortened_in_a_line(stack: ScansionStack, word: str) -> None:
    assert {o.weights for o in options(stack, f"{word} دل")} == {(2,)}


@pytest.mark.parametrize(
    ("word", "expected"),
    [("کیا", ((2,), (1, 0))), ("اور", ((2, 1), (2,))), ("بہ", ((1,),))],
)
def test_homographs(
    stack: ScansionStack, word: str, expected: tuple[tuple[int, ...], ...]
) -> None:
    assert readings(stack, word) == expected


@pytest.mark.parametrize("word", ["کہ", "نہ", "پہ"])
def test_short_words_are_long_only_by_ishba(stack: ScansionStack, word: str) -> None:
    assert readings(stack, word) == ((1,),)
    short, long = options(stack, f"{word} دل")
    assert (short.weights, short.licenses) == ((1,), ())
    assert long.weights == (2,)
    assert [u.kind for u in long.licenses] == [LicenseKind.ISHBA]
    assert long.optional_licenses == 1


@pytest.mark.parametrize(
    ("raw", "slug", "expected"),
    [
        ("کیا کیا خضر نے سکندر سے", "khafif_musaddas_makhbun_mahzuf",
         {0: (2,), 1: (1, 2), 3: (2,), 5: (2,)}),
        ("نہ تھا کچھ تو خدا تھا کچھ نہ ہوتا تو خدا ہوتا", "hazaj_musamman_salim",
         {0: (1,), 1: (2,), 2: (2,), 3: (2,), 7: (1,)}),
        ("وہ شب و روز و ماہ و سال کہاں", "khafif_musaddas_makhbun_mahzuf", {0: (2,)}),
        ("کہتے ہیں کہ غالب کا ہے اندازِ بیاں اور", "hazaj_musamman_akhrab_makfuf_mahzuf",
         {1: (1,), 2: (1,), 4: (1,), 5: (1,)}),
        ("جو نہیں جانتے وفا کیا ہے", "khafif_musaddas_makhbun_mahzuf",
         {0: (2,), 4: (2,), 5: (2,)}),
        ("دل ہی تو ہے نہ سنگ و خشت درد سے بھر نہ آئے کیوں", "rajaz_musamman_matwi_makhbun",
         {2: (1,), 3: (2,), 13: (2,)}),
    ],
)
def test_classical_lines(
    stack: ScansionStack, raw: str, slug: str, expected: dict[int, tuple[int, ...]]
) -> None:
    best = stack.engine.scan(raw, CONFIG).dominant
    assert best is not None
    assert best.meter.slug == slug
    assert {i: best.word_weights[i] for i in expected} == expected


@pytest.mark.parametrize("word", ["مے", "پے", "طے", "نو", "ضو", "نَے", "رَو"])
def test_a_glide_is_carried_over_to_an_alif(stack: ScansionStack, word: str) -> None:
    # may ends in a consonant, so mai āshām is ma-yā-shām
    for following in ("آشام", "اثر"):
        found = [o for o in options(stack, f"{word} {following}") if o.weights == (1,)]
        assert [[u.kind for u in o.licenses] for o in found] == [[LicenseKind.WORD_GRAFTING]]
    assert (1,) not in {o.weights for o in options(stack, f"{word} دل")}


@pytest.mark.parametrize("word", ["تا", "جا", "گو", "رو", "نے", "سے"])
def test_a_plain_long_vowel_is_not_carried_over(stack: ScansionStack, word: str) -> None:
    for option in options(stack, f"{word} آشام"):
        assert LicenseKind.WORD_GRAFTING not in {u.kind for u in option.licenses}


@pytest.mark.parametrize(
    ("raw", "slug"),
    [
        # mund, closed: another word than the suffix mand
        ("مند گئیں کھولتے ہی کھولتے آنکھیں غالب", "ramal_musamman_makhbun_mahzuf"),
        ("یورپ کی غلامی پہ رضا مند ہوا تُو", "hazaj_musamman_akhrab_makfuf_mahzuf"),
        ("گتھی مہتاب سے اٹھتی تھی لہر پانی میں", "ramal_musamman_makhbun_mahzuf"),
        ("چاروں طرف سے جنگل جلتا دہر دہر تھا", "mudari_musamman_akhrab"),
        ("ہم تک نہیں پہنچتی گل کی خبر عطر کچھ", "mudari_musamman_akhrab"),
        ("عشق کی چوٹیں پے در پے جو اٹھائی گئیں گھائل ہے دل", "hindi_mutaqarib_musamman_mudaaf"),
    ],
)
def test_lines_of_the_ruled_words(stack: ScansionStack, raw: str, slug: str) -> None:
    best = stack.engine.scan(raw, CONFIG).dominant
    assert best is not None
    assert best.meter.slug == slug


def test_mai_asham(stack: ScansionStack) -> None:
    best = stack.engine.scan("مرے ساغر سے جھجکتے ہیں مے آشام ابھی", CONFIG).dominant
    assert best is not None
    assert best.meter.slug == "ramal_musamman_makhbun_mahzuf"
    assert best.word_weights[5] == (1,)
    assert LicenseKind.WORD_GRAFTING in {u.kind for u in best.licenses if u.word_index == 5}


def test_jiyon_is_also_a_word_of_two_syllables(stack: ScansionStack) -> None:
    """jyuuN, "like", and jiyoN, "lives" (C-35)."""
    (reading,) = stack.engine.scan("جیوں", CONFIG).readings
    assert (reading.weights, *reading.alternatives) == ((2,), (1, 0))
