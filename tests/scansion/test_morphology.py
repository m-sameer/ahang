"""Unknown words taken apart, up to two layers deep (LEGACY_SPEC C-50).

Each word is hidden from the dictionary first, as a word on record is never taken apart.
"""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest

from aruuz.core import LexiconEntry, legacy_glyph_to_weight
from aruuz.scansion.compose import ScansionStack, build_stack
from aruuz.scansion.indic import Indic, load_indic
from aruuz.scansion.lexicon import SqliteLexicon
from aruuz.scansion.meter_data import MeterDataError
from aruuz.scansion.normalizer import UrduNormalizer
from aruuz.scansion.persian import Persian, load_persian
from aruuz.scansion.roots import Analysis

DATA = Path(__file__).resolve().parents[2] / "data"
INDIC = Indic(load_indic(DATA))
PERSIAN = Persian(load_persian(DATA))


class _Without(SqliteLexicon):
    def __init__(self, word: str) -> None:
        super().__init__(DATA / "aruuz_nigar.db")
        self._word = word

    def lookup(self, surface: str) -> LexiconEntry | None:
        return None if surface == self._word else super().lookup(surface)


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(DATA)


def w(code: str) -> tuple[int, ...]:
    return tuple(map(legacy_glyph_to_weight, code))


def analyses(word: str) -> list[Analysis]:
    lexicon = _Without(word)
    return [a for origin in (PERSIAN, INDIC) for a in origin.analyses(word, lexicon)]


def readings(stack: ScansionStack, word: str) -> list[tuple[int, ...]]:
    (r,) = stack.scanner.read(UrduNormalizer().normalize(word), _Without(word))
    return [r.weights, *r.alternatives]


# --- prefixes and suffixes


@pytest.mark.parametrize(
    ("word", "prefixes", "stem", "suffixes", "code"),
    [
        ("بیدرد", ("بی",), "درد", (), "==-"),
        ("نادار", ("نا",), "دار", (), "==-"),
        ("ہمسفر", ("ہم",), "سفر", (), "=-="),
        ("بدنصیب", ("بد",), "نصیب", (), "=-=-"),
        ("غیرحاضر", ("غیر",), "حاضر", (), "=-=="),
        ("دولتمند", (), "دولت", ("مند",), "===-"),
        ("جہاندار", (), "جہان", ("دار",), "-=-=-"),
        ("دردناکی", (), "درد", ("ناکی",), "=-=x"),
        ("باغستان", (), "باغ", ("ستان",), "===-"),
    ],
)
def test_one_affix(
    word: str, prefixes: tuple[str, ...], stem: str, suffixes: tuple[str, ...], code: str
) -> None:
    parts = (prefixes, stem, suffixes)
    found = [a for a in analyses(word) if (a.prefixes, a.stem, a.suffixes) == parts]
    assert found and w(code) in found[0].readings


@pytest.mark.parametrize(
    ("word", "prefixes", "stem", "suffixes", "code"),
    [
        ("بےوفائی", ("بے",), "وفا", ("ئی",), "=-=x"),
        ("بیوفائی", ("بی",), "وفا", ("ئی",), "=-=x"),
        ("بیدردوں", ("بی",), "درد", ("وں",), "==x"),
        ("شرابخانوں", (), "شراب", ("خانہ", "وں"), "-=-=x"),
        ("شرابخانے", (), "شراب", ("خانہ", "ے"), "-=-=x"),
    ],
)
def test_two_layers(
    stack: ScansionStack,
    word: str,
    prefixes: tuple[str, ...],
    stem: str,
    suffixes: tuple[str, ...],
    code: str,
) -> None:
    parts = (prefixes, stem, suffixes)
    found = [a for a in analyses(word) if (a.prefixes, a.stem, a.suffixes) == parts]
    assert found and found[0].usual == w(code)
    assert readings(stack, word)[0] == w(code)


def test_no_more_than_two_layers() -> None:
    assert not analyses("نابیدردوں")
    assert all(len(a.prefixes) + len(a.suffixes) <= 2 for a in analyses("بےوفائیوں"))


# --- the last consonant opens the ending (wasl inside a word)


@pytest.mark.parametrize(
    ("word", "stem", "code"),
    [
        ("خبری", "خبر", "--x"),  # -= and a vowel
        ("مشکلوں", "مشکل", "=-x"),  # ==
        ("کتابوں", "کتاب", "-=x"),  # -=-: the short is taken up
        ("خطرات", "خطر", "--=-"),
    ],
)
def test_an_ending_in_a_vowel_takes_the_last_consonant(word: str, stem: str, code: str) -> None:
    assert w(code) in {r for a in analyses(word) if a.stem == stem for r in a.readings}


def test_every_reading_of_the_stem_is_there_but_one_is_usual(stack: ScansionStack) -> None:
    entry = stack.lexicon.lookup("ناامید")
    assert entry is not None and len(entry.readings) == 2
    (found,) = [a for a in PERSIAN.analyses("ناامیدی", stack.lexicon) if a.stem == "ناامید"]
    assert set(found.readings) == {w("=-=x"), w("===x")}
    assert found.usual == PERSIAN.derived("ناامیدی", stack.lexicon) == w("=-=x")


# --- stems in a vowel or a silent he


@pytest.mark.parametrize(
    ("word", "stem", "code"),
    [
        ("پردوں", "پردہ", "=x"),
        ("پردے", "پردہ", "=x"),
        ("دیوانگی", "دیوانہ", "==-x"),
        ("بندگاں", "بندہ", "=-="),
        ("لڑکیوں", "لڑکی", "=-x"),
        ("لڑکیاں", "لڑکی", "=-x"),
        ("تمناؤں", "تمنا", "-==x"),
        ("دعائیں", "دعا", "-=x"),
        ("بنایا", "بنا", "-=x"),
    ],
)
def test_a_stem_in_a_vowel_or_a_silent_he(word: str, stem: str, code: str) -> None:
    assert w(code) in {r for a in analyses(word) if a.stem == stem for r in a.readings}


@pytest.mark.parametrize("word", ["گلیوں", "صدیاں"])
def test_a_ye_closes_the_only_short_syllable_before_it(stack: ScansionStack, word: str) -> None:
    """gal-yoN; ga-li-yoN is possible too, but not the usual reading."""
    (found,) = [a for a in analyses(word) if a.stem.endswith("ی")]
    assert found.usual == readings(stack, word)[0] == w("=x")
    assert w("--x") in found.readings


@pytest.mark.parametrize("word", ["نگاہوں", "گواہوں"])
def test_a_sounded_he_is_not_dropped(stack: ScansionStack, word: str) -> None:
    """It opens the ending as any consonant does, which the spelling rules know."""
    assert not analyses(word)
    assert readings(stack, word)[0] == w("-=x")


@pytest.mark.parametrize(
    ("word", "code"), [("بیدردی", "==x"), ("دیوانگی", "==-x"), ("بےوفائی", "=-=x")]
)
def test_an_izafat_is_left_to_the_licenses(stack: ScansionStack, word: str, code: str) -> None:
    """The word is read as it is without one: the matcher adds what the izafat does."""
    line = UrduNormalizer().normalize(word + "\u0650 دل")
    assert stack.scanner.read(line, _Without(word))[0].weights == w(code)


# --- words that only look as if they had an affix


@pytest.mark.parametrize(
    "word", ["بیٹا", "نام", "ناز", "باغ", "بازار", "لاکھ", "ہمت", "کمر", "بدن"]
)
def test_a_word_that_only_looks_so_is_not_taken_apart(word: str) -> None:
    assert not analyses(word)


@pytest.mark.parametrize("word", ["مجنوں", "مضموں", "زمیں", "آسماں"])
def test_a_ghunna_that_was_a_noon_is_no_ending(word: str) -> None:
    assert not analyses(word)


def test_an_uncertain_affix_stays_behind_the_guess(stack: ScansionStack) -> None:
    lexicon = _Without("رسوائی")
    assert PERSIAN.derived("رسوائی", lexicon) == INDIC.derived("رسوائی", lexicon) == ()
    found = analyses("رسوائی")
    assert found and not any(a.is_sure for a in found)
    assert found[0].usual in readings(stack, "رسوائی")


def test_a_join_that_names_no_letter_is_refused(tmp_path: Path) -> None:
    text = (DATA / "persian.yaml").read_text(encoding="utf-8")
    assert "\njoins:\n" in text
    shutil.copy(DATA / "indic.yaml", tmp_path / "indic.yaml")
    bad = text.replace("\njoins:\n", '\njoins:\n  - {ending: ؤں, after: [], weights: "=x"}\n')
    (tmp_path / "persian.yaml").write_text(bad, encoding="utf-8")
    with pytest.raises(MeterDataError, match="ؤں"):
        load_persian(tmp_path)
