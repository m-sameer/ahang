"""Words as a root and an ending, Indic and Persian (LEGACY_SPEC C-49)."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest

from aruuz.core import LexiconEntry, legacy_glyph_to_weight
from aruuz.scansion.compose import ScansionStack, build_stack
from aruuz.scansion.corrections import Status, load_corrections
from aruuz.scansion.indic import Indic, load_indic
from aruuz.scansion.lexicon import SqliteLexicon
from aruuz.scansion.meter_data import MeterDataError
from aruuz.scansion.normalizer import UrduNormalizer
from aruuz.scansion.persian import Persian, load_persian
from aruuz.scansion.roots import with_ending

DATA = Path(__file__).resolve().parents[2] / "data"
INDIC = Indic(load_indic(DATA))
PERSIAN = Persian(load_persian(DATA))


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(DATA)


class _Without(SqliteLexicon):
    def __init__(self, word: str) -> None:
        super().__init__(DATA / "aruuz_nigar.db")
        self._word = word

    def lookup(self, surface: str) -> LexiconEntry | None:
        return None if surface == self._word else super().lookup(surface)


def w(code: str) -> tuple[int, ...]:
    return tuple(map(legacy_glyph_to_weight, code))


def readings(stack: ScansionStack, word: str) -> list[tuple[int, ...]]:
    (r,) = stack.scanner.read(UrduNormalizer().normalize(word), stack.lexicon)
    return [r.weights, *r.alternatives]


@pytest.mark.parametrize(
    ("root", "ending", "codes"),
    [
        ("=-", "ی", ["=x"]),  # پیاس, پیاسی
        ("-=-", "وں", ["-=x"]),
        ("=-", "یاں", ["=-x"]),
        ("=", "ے", ["-x"]),  # اٹھ, اٹھے
        ("=", "نا", ["=x"]),
        ("-=", "ا", ["=x"]),  # سمجھ, سمجھا
        ("-=", "تا", ["-=x"]),
        ("==", "یں", ["=-x"]),
    ],
)
def test_an_ending_takes_the_last_consonant(root: str, ending: str, codes: list[str]) -> None:
    assert with_ending(w(root), ending) == tuple(map(w, codes))


def test_a_consonant_may_be_doubled_before_a_vowel_only() -> None:
    assert with_ending(w("="), "ے", doubled=True) == (w("-x"), w("=x"))
    assert with_ending(w("="), "نا", doubled=True) == (w("=x"),)


def test_a_root_may_be_declared_to_keep_its_vowel(stack: ScansionStack) -> None:
    assert with_ending(w("-="), "ا", keeps_vowel=True) == (w("--x"),)
    for form in ("سنورا", "سنورے", "سنوری"):
        assert readings(stack, form) == [w("=x"), w("--x")]
    assert readings(stack, "سنورنا") == [w("-=x")]


@pytest.mark.parametrize(
    ("form", "codes"),
    [("مہنگوں", ["=x"]), ("پیالا", ["-=x", "=x"]), ("پیارے", ["=x", "-=x"])],
)
def test_the_readings_the_user_approved(
    stack: ScansionStack, form: str, codes: list[str]
) -> None:
    assert readings(stack, form) == [w(code) for code in codes]


@pytest.mark.parametrize(
    ("word", "code"),
    [
        ("نادار", "==-"),
        ("خطرات", "--=-"),
        ("باغستان", "===-"),
        ("گلستانی", "-==x"),
        ("بدنصیبی", "=-=x"),
        ("جہاندار", "-=-=-"),
    ],
)
def test_an_affix_is_joined_to_a_known_word(word: str, code: str) -> None:
    """Each word is taken out of the dictionary first, if it is there."""
    lexicon = _Without(word)
    assert PERSIAN.derived(word, lexicon) == w(code)


def test_samarqandi_is_read_from_samarqand(stack: ScansionStack) -> None:
    assert readings(stack, "سمرقند") == [w("-==-")]
    assert readings(stack, "سمرقندی")[0] == w("-==x")


def test_umeedon_has_both_readings_as_umeeden_does(stack: ScansionStack) -> None:
    assert readings(stack, "امیدوں") == readings(stack, "امیدیں") == [w("-=x"), w("==x")]


@pytest.mark.parametrize("form", ["پیاسی", "پیاسے", "پیاسوں"])
def test_the_forms_of_a_declared_root(stack: ScansionStack, form: str) -> None:
    assert INDIC.forms[form] == (w("=x"), w("-=x"))
    assert readings(stack, form) == [w("=x"), w("-=x")]


def test_a_ruling_on_one_form_goes_before_its_family(stack: ScansionStack) -> None:
    assert INDIC.forms["پیاسا"] == (w("=x"), w("-=x"))
    assert readings(stack, "پیاسا") == [w("=x")]


def test_every_declared_form_is_in_the_lexicon_unless_ruled_otherwise(
    stack: ScansionStack,
) -> None:
    ruled = {
        row.surface
        for row in load_corrections(DATA / "corrections.yaml", DATA / "corrections_done.yaml")
        if row.status is Status.APPROVED
    }
    declared = {**INDIC.forms, **PERSIAN.forms}
    for word in declared.keys() - PERSIAN.verb_forms.keys() - ruled:
        entry = stack.lexicon.lookup(word)
        assert entry is not None and entry.readings == declared[word], word


@pytest.mark.parametrize(
    ("word", "code"),
    [
        ("جانتے", "=-x"),  # as جاننا
        ("پہچانتی", "x=-x"),
        ("کلکتے", "==x"),  # as کلکتہ
    ],
)
def test_an_indic_word_is_read_from_its_root(
    stack: ScansionStack, word: str, code: str
) -> None:
    assert stack.lexicon.lookup(word) is None
    assert INDIC.derived(word, stack.lexicon) == w(code)
    assert PERSIAN.derived(word, stack.lexicon) == ()


@pytest.mark.parametrize(
    ("word", "code"),
    [
        ("مشورے", "=-x"),
        ("خبری", "--x"),
        ("نگہبانی", "-==x"),
        ("کیفیتوں", "==-x"),
    ],
)
def test_a_persian_or_arabic_word_is_read_from_its_root(
    stack: ScansionStack, word: str, code: str
) -> None:
    assert stack.lexicon.lookup(word) is None
    assert PERSIAN.derived(word, stack.lexicon) == w(code)
    assert INDIC.derived(word, stack.lexicon) == ()


def test_a_derived_word_has_only_the_usual_reading_of_its_root(stack: ScansionStack) -> None:
    assert readings(stack, "ناامید") == [w("=-=-"), w("===-")]
    assert PERSIAN.derived("ناامیدی", stack.lexicon) == w("=-=x")


def test_an_aspirate_is_no_letter_of_its_own(stack: ScansionStack) -> None:
    assert INDIC.derived("پھرے", stack.lexicon) == ()


@pytest.mark.parametrize(
    ("word", "code"),
    [
        ("بحکم", "-=-"),  # with
        ("بچرخ", "-=-"),
        ("بخون", "-=-"),
        ("بحریم", "--=-"),
        ("بیدرد", "==-"),  # without
        ("بیوفا", "=-="),
        ("بےقرار", "=-=-"),
        ("بیدردوں", "==x"),  # and an ending after it
        ("بیخبری", "=--x"),
    ],
)
def test_with_and_without_are_prefixes(word: str, code: str) -> None:
    assert PERSIAN.derived(word, _Without(word)) == w(code)


def test_without_goes_before_an_indic_word_too(stack: ScansionStack) -> None:
    assert INDIC.derived("بےکلی", stack.lexicon) == w("=-x")


@pytest.mark.parametrize("word", ["بسکہ", "برقعہ", "بابا", "باختر", "بیان", "بدل"])
def test_a_word_that_only_begins_so_has_no_prefix(word: str) -> None:
    lexicon = _Without(word)
    assert not any(a.prefixes for a in PERSIAN.analyses(word, lexicon))


@pytest.mark.parametrize("word", ["بحکم", "بچرخ", "بخون", "بیدرد", "بیوفا"])
def test_words_with_these_prefixes_need_no_row(stack: ScansionStack, word: str) -> None:
    rows = load_corrections(DATA / "corrections.yaml", DATA / "corrections_done.yaml")
    assert word not in {row.surface for row in rows}
    assert stack.lexicon.lookup(word) is None


def test_only_a_persian_root_keeps_its_vowel_before_ye(stack: ScansionStack) -> None:
    assert INDIC.derived("سمجھی", stack.lexicon) == ()  # left to the spelling rules
    assert readings(stack, "سمجھی") == [w("=x")]


@pytest.mark.parametrize("word", ["مجنوں", "مضموں", "محزوں"])
def test_a_noon_that_became_ghunna_is_no_plural(stack: ScansionStack, word: str) -> None:
    assert PERSIAN.derived(word, stack.lexicon) == INDIC.derived(word, stack.lexicon) == ()
    assert readings(stack, word)[0] == w("=x")


@pytest.mark.parametrize(
    ("name", "load"), [("indic.yaml", load_indic), ("persian.yaml", load_persian)]
)
@pytest.mark.parametrize(
    ("row", "message"),
    [
        ('{root: پیاسا, weights: ["=-"], forms: [noun], status: approved}', "last consonant"),
        ('{root: پیاز, weights: ["=x"], forms: [noun], status: approved}', "bad weights"),
        ('{root: پیاز, weights: ["=-"], forms: [nuon], status: approved}', "unknown forms"),
    ],
)
def test_a_wrong_family_is_refused(
    tmp_path: Path, name: str, load: Callable[[Path], object], row: str, message: str
) -> None:
    shutil.copy(DATA / name, tmp_path / name)
    with (tmp_path / name).open("a", encoding="utf-8") as file:
        file.write(f"  - {row}\n")
    with pytest.raises(MeterDataError, match=message):
        load(tmp_path)
