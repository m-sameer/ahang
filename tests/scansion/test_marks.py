"""Written marks as constraints: they rule readings out instead of being ignored."""

from __future__ import annotations

import pytest

from aruuz.core import legacy_glyph_to_weight
from aruuz.scansion.marks import constrain, marked_readings


def w(code: str) -> tuple[int, ...]:
    return tuple(legacy_glyph_to_weight(c) for c in code)


@pytest.mark.parametrize(
    ("word", "codes"),
    [
        ("مَرکب", {"==", "--=", "-=-"}),  # mar-kab, ma-ra-kab, ma-rakb; never mu-rak-kab
        ("رکھّو", {"=x"}),  # the doubled letter closes the syllable before it
        ("کرّاری", {"==x"}),
        ("فِکْر", {"=-"}),
        ("نُہ", {"="}),
        ("دین٘دار", {"==-"}),  # ghunna: the noon is not counted
        ("لَہٗ", {"-="}),  # the inverted pesh is a long vowel
        ("غَزَل", {"-="}),
    ],
)
def test_readings_that_the_marks_allow(word: str, codes: set[str]) -> None:
    assert set(marked_readings(word)) == {w(code) for code in codes}


def test_a_word_without_marks_is_left_alone() -> None:
    assert constrain("مرکب", (w("-=="),), ("مُرَکَّب",)) == (w("-=="),)


def test_an_izafat_or_a_mark_on_the_last_letter_constrains_nothing() -> None:
    assert constrain("مرکبِ", (w("-=="),), ("مُرَکَّب",)) == (w("-=="),)


def test_marks_that_the_dictionary_shares_change_nothing() -> None:
    assert constrain("مُرکب", (w("-=="),), ("مُرَکَّب",)) == (w("-=="),)


def test_another_short_vowel_leads_but_the_dictionary_stays() -> None:
    """Printed short vowels can be wrong, so they win only at a cost."""
    found = constrain("مَرکب", (w("-=="),), ("مُرَکَّب",))
    assert found[0] == w("==")
    assert found[-1] == w("-==")


def test_a_tashdid_that_the_dictionary_lacks_wins_outright() -> None:
    assert constrain("امّید", (w("-=-"),), ("اُمِید",)) == (w("==-"),)


def test_a_jazm_wins_outright() -> None:
    assert constrain("نزْع", (w("-="),), ("نَزَع",)) == (w("=-"),)


@pytest.mark.parametrize("word", ["میّسر", "میسرّ"])
def test_a_tashdid_one_letter_off_is_the_dictionarys_own(word: str) -> None:
    assert constrain(word, (w("-=="),), ("مُیَسَّر",)) == (w("-=="),)


def test_of_two_words_spelled_alike_the_marks_choose() -> None:
    readings = (w("-=="), w("=="))
    assert constrain("مَرکب", readings, ("مُرَکَّب", "مَرْکَب"))[0] == w("==")


# --- what a mark does not say ------------------------------------------------------


@pytest.mark.parametrize(
    ("word", "reading"),
    [("امیّد", "==-"), ("تصّدق", "-==")],
)
def test_a_tashdid_one_letter_off_keeps_the_reading_it_was_meant_for(
    word: str, reading: str
) -> None:
    assert constrain(word, (w(reading),)) == (w(reading),)


def test_of_two_words_the_one_with_the_tashdid_stays() -> None:
    readings = (w("-=="), w("=="))
    assert constrain("میسّر", readings, ("مُیَسَّر", "مَیسِر"))[0] == w("-==")


@pytest.mark.parametrize(("word", "code"), [("خُود", "="), ("ہُوئے", "-x"), ("ہُوئی", "-x")])
def test_a_pesh_before_waw_does_not_say_how_long_the_vowel_is(word: str, code: str) -> None:
    assert constrain(word, (w(code),)) == (w(code),)


def test_a_zer_before_ye_and_a_vowel_does() -> None:
    assert constrain("کِیا", (w("="),))[0] == w("-x")


def test_a_ye_without_a_mark_may_be_a_consonant() -> None:
    assert constrain("تربَیت", (w("=-="),), ("تَرْبِیَت",)) == (w("=-="),)


def test_the_tashdid_of_a_letter_written_twice_adds_nothing() -> None:
    assert constrain("اللّٰہی", (w("==x"),)) == (w("==x"),)


def test_a_long_vowel_before_a_doubled_letter_may_count_it() -> None:
    assert constrain("مادّہ", (w("=x"), w("=-x")), ()) == (w("=x"), w("=-x"))


def test_a_marked_word_that_the_dictionary_reads_otherwise_is_read_as_marked() -> None:
    assert w("--=") in constrain("حَرَکت", (w("=="),), ("حَرْکَت",))


def test_a_tashdid_moves_to_no_place_where_it_would_be_silent() -> None:
    assert constrain("امیّد", (w("-=-"), w("==-")), ("اُمِید",)) == (w("==-"),)


def test_a_spelling_that_agrees_settles_which_word_is_meant() -> None:
    readings = (w("-=="), w("=="))
    assert constrain("میسّر", readings, ("مُیَسَّر", "مَیسِر")) == (w("-=="),)


def test_the_tashdid_of_an_unknown_word_stays_where_it_is() -> None:
    assert constrain("ربّانی", (w("-=x"),), on_record=False) == (w("==x"),)


@pytest.mark.parametrize(("word", "code"), [("اِلٰہ", "-=-"), ("رحمٰن", "==-")])
def test_a_khari_zabar_is_a_long_vowel(word: str, code: str) -> None:
    assert w(code) in marked_readings(word)


def test_a_doubled_letter_after_the_same_one_is_still_doubled() -> None:
    assert constrain("ننھّی", (w("-x"), w("=x")), on_record=False) == (w("=x"),)
