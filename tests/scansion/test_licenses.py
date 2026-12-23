"""Licenses as pure, repeatable transformations with exact spans (C-5, C-7)."""

from __future__ import annotations

from pathlib import Path

import pytest

from aruuz.core import LicenseKind, ReadingSource, WordReading, legacy_glyph_to_weight
from aruuz.scansion.licenses import LicenseRules, load_license_rules, word_options
from aruuz.scansion.meter_data import MeterDataError
from aruuz.scansion.normalizer import UrduNormalizer

DATA = Path(__file__).resolve().parents[2] / "data"


@pytest.fixture(scope="module")
def rules() -> LicenseRules:
    return load_license_rules(DATA)


def codes(rules: LicenseRules, text: str, *readings: str, known: bool = True) -> list[set[str]]:
    line = UrduNormalizer().normalize(text)
    source = ReadingSource.LEXICON if known else ReadingSource.HEURISTIC
    parsed = tuple(
        WordReading(i, tuple(legacy_glyph_to_weight(g) for g in code), source)
        for i, code in enumerate(readings)
    )
    return [
        {"".join("x-="[w] for w in o.weights) for o in word}
        for word in word_options(line, parsed, rules)
    ]


@pytest.mark.parametrize(
    ("text", "readings", "expected"),
    [
        # izafat: the final consonant opens a new, flexible syllable
        ("غمِ دل", ("=", "="), [{"xx"}, {"="}]),
        ("وصالِ یار", ("-=-", "=-"), [{"-=x"}, {"=-"}]),
        ("نقشِ پا", ("=", "x"), [{"-x"}, {"x"}]),
        # a silent he that already ends in a short keeps it: sil-si-la-e
        ("سلسلۂ غم", ("=--", "="), [{"=--x"}, {"="}]),
        # waw under an izafat is a consonant: par-ta-ve; a long waw stays possible
        ("پرتوِ خور", ("=x", "="), [{"=-x", "==x"}, {"="}]),
        ("راہِ عشق", ("=-", "=-"), [{"=x"}, {"=-"}]),
        ("نوائے دل", ("-=x", "="), [{"-=x"}, {"="}]),
        # a doubled consonant closes one syllable and opens the next: sir-re
        ("سِرِّ دل", ("=", "="), [{"=x"}, {"="}]),
        ("خاصِّ دل", ("=-", "="), [{"=x"}, {"="}]),
        ("دعاءِ", ("-=",), [{"--x"}]),
        # atf: و joins the word before it and gives up its own weight
        ("سنگ و خشت", ("=-", "-", "=-"), [{"=x"}, {""}, {"=-"}]),
        ("گل و", ("=", "-"), [{"xx"}, {""}]),
        # after an alif it is a syllable of its own, short or long (C-32)
        ("وفا و", ("-=", "-"), [{"-=x"}, {""}]),
        # grafting: a consonant may open the next alif-initial word
        ("دم اندھیرے", ("=", "x=x"), [{"=", "-"}, {"x=x"}]),
        ("عمر اثر", ("=-", "-="), [{"=-", "="}, {"-="}]),
        # final-vowel weakening, optional
        ("ہونے تک", ("==", "="), [{"==", "=x"}, {"="}]),
        ("ہونے ہے", ("==", "x"), [{"=="}, {"x"}]),  # not before an auxiliary (C-7)
        ("کہا کہ", ("-=", "-"), [{"-="}, {"-", "="}]),  # alif is not weakened
        # al: the joined reading (==, =) beside the plain and the grafted one
        ("عینُ الحق", ("=-", "=="), [{"==", "=-", "="}, {"==", "="}]),
    ],
)
def test_license_transformations(
    rules: LicenseRules, text: str, readings: tuple[str, ...], expected: list[set[str]]
) -> None:
    assert codes(rules, text, *readings) == expected


def test_weakening_is_allowed_before_an_alif(rules: LicenseRules) -> None:
    # Legacy refuses this, which is why golden|12 finds no meter there (C-14).
    assert codes(rules, "چاہیے اک", "=-=", "=")[0] == {"=-=", "=-x"}


def test_options_record_licenses_with_raw_spans(rules: LicenseRules) -> None:
    raw = "،سنگ  و خشت"
    line = UrduNormalizer().normalize(raw)
    readings = tuple(
        WordReading(i, w, ReadingSource.LEXICON) for i, w in enumerate(((2, 1), (1,), (2, 1)))
    )
    (option,) = word_options(line, readings, rules)[0]
    (used,) = option.licenses
    assert used.kind is LicenseKind.WAW_E_ATF
    assert raw[used.span.start : used.span.end] == "و"


def test_nasal_split_is_reported(rules: LicenseRules) -> None:
    line = UrduNormalizer().normalize("جھانکتے")
    readings = (
        WordReading(0, (2, 1), ReadingSource.LEXICON),
        WordReading(1, (0,), ReadingSource.LEXICON),
    )
    kinds = {u.kind for u in word_options(line, readings, rules)[1][0].licenses}
    assert LicenseKind.NASAL_CODA_SPLIT in kinds


def test_applying_twice_gives_the_same_result(rules: LicenseRules) -> None:
    line = UrduNormalizer().normalize("سخن و غم")
    readings = tuple(
        WordReading(i, w, ReadingSource.LEXICON) for i, w in enumerate(((1, 2), (1,), (2,)))
    )
    assert word_options(line, readings, rules) == word_options(line, readings, rules)


def test_unknown_license_kind_is_rejected(tmp_path: Path) -> None:
    (tmp_path / "licenses.yaml").write_text(
        "licenses: [{kind: poetic-mood, urdu: x, description: y}]", encoding="utf-8"
    )
    with pytest.raises(MeterDataError, match="poetic-mood"):
        load_license_rules(tmp_path)


def test_waw_under_an_izafat_is_first_of_all_a_consonant(rules: LicenseRules) -> None:
    line = UrduNormalizer().normalize("پرتوِ")
    options = word_options(line, (WordReading(0, (2, 0), ReadingSource.LEXICON),), rules)
    assert options[0][0].weights == (2, 1, 0)


def test_a_doubled_consonant_under_an_izafat_names_both_licenses(rules: LicenseRules) -> None:
    line = UrduNormalizer().normalize("سِرِّ")
    ((option,),) = word_options(line, (WordReading(0, (2,), ReadingSource.LEXICON),), rules)
    assert {u.kind for u in option.licenses} == {LicenseKind.IZAFAT, LicenseKind.TASHDID}
