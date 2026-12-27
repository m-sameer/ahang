"""The qafiya by letter and by sound, and the status of each line."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

import ahang
from ahang import LineQafiya, MismatchKind, QafiyaPolicy, QafiyaStatus
from aruuz.core import QafiyaFaultKind
from aruuz.rhyme.compose import build_rhyme
from aruuz.rhyme.data import load_qafiya_data
from aruuz.rhyme.engine import UrduQafiyaEngine
from aruuz.scansion.lexicon import SqliteLexicon
from aruuz.scansion.normalizer import UrduNormalizer

ROOT = Path(__file__).resolve().parents[2]
EXACT, SAUTI = QafiyaStatus.EXACT_HARFI, QafiyaStatus.VALID_SAUTI
DEFECT, MISMATCH = QafiyaStatus.PROSODIC_DEFECT, QafiyaStatus.HARD_MISMATCH


@pytest.fixture(scope="module")
def engine() -> UrduQafiyaEngine:
    return build_rhyme(ROOT / "data", SqliteLexicon(ROOT / "data" / "aruuz_nigar.db"))


def judge(
    engine: UrduQafiyaEngine, *lines: str, policy: QafiyaPolicy = QafiyaPolicy.ALLOW_SAUTI
) -> tuple[LineQafiya, ...]:
    return engine.judge([UrduNormalizer().normalize(line) for line in lines], policy)


@pytest.mark.parametrize(
    ("words", "odd", "status", "defect"),
    [
        (("خاص", "پاس", "راس"), 0, SAUTI, None),  # the odd one, though it is first
        (("راہ", "صلاح", "نگاہ"), 1, SAUTI, None),
        (("پردہ", "آیا", "شیدا"), 0, SAUTI, None),  # a silent he
        (("دعویٰ", "دعوا", "صحرا"), 0, SAUTI, None),
        (("خاک", "طاق", "پاک"), 1, DEFECT, QafiyaFaultKind.IKFA),  # q is not k
        (("بات", "ذات", "گھاٹ"), 2, DEFECT, QafiyaFaultKind.IKFA),  # nor a dental a retroflex
        (("کتاب", "آپ", "خواب"), 1, DEFECT, QafiyaFaultKind.IKFA),
        (("نار", "نور", "کار"), 1, DEFECT, QafiyaFaultKind.SINAD),
        (("بھاگ", "آگ", "دل"), 2, MISMATCH, None),
        (("گاڑ", "داڑھ", "پہاڑ"), 1, DEFECT, QafiyaFaultKind.IKFA),
        (("بات", "یاد", "رات"), 1, DEFECT, QafiyaFaultKind.IKFA),  # voiced
        (("پاس", "راز", "گھاس"), 1, DEFECT, QafiyaFaultKind.IKFA),
        (("نام", "جان", "کام"), 1, DEFECT, QafiyaFaultKind.IKFA),  # said near by
        (("حال", "یار", "سال"), 1, DEFECT, QafiyaFaultKind.IKFA),
        (("ساتھ", "بات", "ہاتھ"), 1, DEFECT, QafiyaFaultKind.IKFA),  # aspirated
        (("یاد", "گھاٹ", "شاد"), 1, MISMATCH, None),  # each is near ت, not the other
    ],
)
def test_the_odd_line_is_named(
    engine: UrduQafiyaEngine,
    words: tuple[str, ...],
    odd: int,
    status: QafiyaStatus,
    defect: QafiyaFaultKind | None,
) -> None:
    found = judge(engine, *(f"{word} ہے" for word in words))
    assert (found[odd].status, found[odd].defect) == (status, defect)
    assert [f.status for f in found if f.line != odd] == [EXACT, EXACT]


@pytest.mark.parametrize(
    "words",
    [
        ("چند", "پیوند", "قند"),  # a waw that is a consonant
        ("ہنرمند", "پیوند", "بلند"),
        ("اول", "کنول", "غزل"),
        ("خبر", "بھنور", "نظر"),
        ("مگس", "بوالہوس", "قفس"),
        ("اول", "اطول", "غزل"),  # not in the dictionary: the waw may be one
        ("کف", "طرف", "صف"),  # said in two ways, one of them without marks on record
        ("آہنگ", "فرہنگ", "رنگ"),  # weighed without its last letter
        ("انجمن", "رین", "چمن"),  # ra-yan, as Wali says it
        ("چین", "رین", "نین"),  # and rain
        ("بین", "رین", "نین"),
        ("دلیر", "سویر", "شیر"),  # so is this, and its ye is a vowel
    ],
)
def test_a_true_rhyme_is_no_sinad(engine: UrduQafiyaEngine, words: tuple[str, ...]) -> None:
    assert [f.status for f in judge(engine, *(f"{w} ہے" for w in words))] == [EXACT] * 3


@pytest.mark.parametrize(
    "words",
    [
        ("نار", "نور", "کار"),
        ("نظر", "دور", "سفر"),
        ("نظر", "تیر", "سفر"),
        ("صبر", "نظر", "ابر"),
    ],
)
def test_a_true_sinad_is_still_found(engine: UrduQafiyaEngine, words: tuple[str, ...]) -> None:
    assert judge(engine, *(f"{w} ہے" for w in words))[1].defect is QafiyaFaultKind.SINAD


def test_a_matla_that_rhymes_by_its_suffix_is_a_defect(engine: UrduQafiyaEngine) -> None:
    found = judge(engine, "دردمند", "حاجتمند")
    assert (found[1].status, found[1].defect) == (DEFECT, QafiyaFaultKind.ITA)


def test_another_vowel_on_the_rawi_is_iqwa(engine: UrduQafiyaEngine) -> None:
    found = judge(engine, "قلمِ یار", "المُ یار", "ستمِ یار")
    assert (found[1].status, found[1].defect) == (DEFECT, QafiyaFaultKind.IQWA)


def test_a_line_without_the_radif_is_a_mismatch(engine: UrduQafiyaEngine) -> None:
    found = judge(engine, "رخسار کا", "زنار کا", "بازار کا", "دستار کی")
    assert (found[3].status, found[3].surface) == (MISMATCH, "")
    assert found[3].mismatch is MismatchKind.RADIF_MISSING


def test_a_noon_for_a_ghunna_is_no_ikfa(engine: UrduQafiyaEngine) -> None:
    found = judge(engine, "نہاں", "گمان", "جہاں")
    assert (found[1].status, found[1].defect) == (MISMATCH, None)
    assert found[1].mismatch is MismatchKind.GHUNNA


@pytest.mark.parametrize("words", [("خاص", "پاس", "راس"), ("صلاح", "راہ", "نگاہ")])
def test_strictly_a_rhyme_by_sound_is_a_mismatch(
    engine: UrduQafiyaEngine, words: tuple[str, ...]
) -> None:
    lines = [f"{word} ہے" for word in words]
    found = judge(engine, *lines, policy=QafiyaPolicy.STRICT_HARFI)
    assert (found[0].status, found[0].defect) == (MISMATCH, None)
    assert found[0].mismatch is MismatchKind.ORTHOGRAPHIC
    assert found[1].status is EXACT


def test_letters_of_one_sound_are_never_ikfa() -> None:
    data = load_qafiya_data(ROOT / "data")
    letters = {letter for row in data.near_sound for letter in row}
    assert all(data.sound_of(letter) == letter for letter in letters)
    assert not data.are_near("ن", "ں")
    assert data.are_near("ث", "ز")  # as س is


@pytest.mark.parametrize(
    ("words", "key"),
    [
        (("خاص", "پاس", "میراث"), "aːs"),
        (("ناز", "محاذ", "ریاض"), "aːz"),
        (("بات", "احتیاط", "حیات"), "aːt"),
        (("راہ", "صلاح", "نگاہ"), "aːh"),
        (("پردہ", "آیا", "شیدا"), "aː"),
        (("نظر", "سفر", "قمر"), "ar"),
        (("آتا", "جاتا", "لاتا"), "aːtaː"),
    ],
)
def test_words_that_rhyme_by_sound_have_one_key(
    engine: UrduQafiyaEngine, words: tuple[str, ...], key: str
) -> None:
    assert {f.sauti_key for f in judge(engine, *words)} == {key}


@pytest.mark.parametrize("pair", [("خاک", "طاق"), ("بات", "گھاٹ"), ("نار", "پہاڑ")])
def test_sounds_that_stay_apart(engine: UrduQafiyaEngine, pair: tuple[str, str]) -> None:
    keys = [f.sauti_key for f in judge(engine, *pair)]
    assert len(set(keys)) == 2


def test_the_letters_and_the_place_come_with_it(engine: UrduQafiyaEngine) -> None:
    line = "ترک کر تسبی کو ہے مشتاق تجھ زنار کا"
    found = judge(engine, "چاند کوں ہے آسماں پر رشک تجھ رخسار کا", line)[1]
    assert found.span is not None and found.anatomy is not None
    assert line[found.span.start : found.span.end] == found.surface == "زنار"
    assert (found.anatomy.ridf, found.anatomy.rawi) == ("ا", "ر")


def test_lines_that_do_not_rhyme_get_no_status(engine: UrduQafiyaEngine) -> None:
    assert judge(engine, "دل", "جان") == ()


def test_only_the_rhyming_lines_of_a_ghazal_are_judged() -> None:
    lines = ["آہ کا اثر", "دل کا سفر", "یہ نہیں ملا", "آج کی نظر", "وہ گیا کہاں", "اپنا ہی گہر"]
    found = ahang.load().qafiya_status(lines)
    assert [f.line for f in found] == [0, 1, 3, 5]


def test_the_ghazals_of_ghalib_and_mir_have_no_defect(engine: UrduQafiyaEngine) -> None:
    rows = (ROOT / "tests" / "golden" / "qafiya.jsonl").read_text(encoding="utf-8").splitlines()
    statuses = [f.status for row in rows for f in judge(engine, *json.loads(row)["lines"])]
    assert len(statuses) == 3765
    assert set(statuses) == {EXACT, SAUTI}
