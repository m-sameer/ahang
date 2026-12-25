"""The letters heard in each syllable of a scanned line."""

from __future__ import annotations

from pathlib import Path

import pytest

from aruuz.core import ScansionEngine, ScoringConfig
from aruuz.scansion.compose import build_stack
from aruuz.scansion.spoken import syllables_of


@pytest.fixture(scope="module")
def engine() -> ScansionEngine:
    return build_stack(Path(__file__).resolve().parents[2] / "data").engine


def spoken(engine: ScansionEngine, line: str) -> list[tuple[str, ...]]:
    result = engine.scan(line, ScoringConfig())
    candidate = result.candidates[0]
    found = syllables_of(result.line, candidate)
    for letters, weights in zip(found, candidate.word_weights, strict=True):
        assert len(letters) in ({0} if not weights else {1, len(weights)})
    return [tuple(text for text, _ in word) for word in found]


@pytest.mark.parametrize(
    ("line", "syllables"),
    [
        ("آہ کو چاہیے اک عمر اثر ہونے تک", "آ ہ|کو|چا ہ یے|اک|عم ر|ا ثر|ہو نے|تک"),
        (
            "ہزاروں خواہشیں ایسی کہ ہر خواہش پہ دم نکلے",
            "ہ زا روں|خوا ہ شیں|ای سی|کہ|ہر|خوا ہش|پہ|دم|نک لے",
        ),
    ],
)
def test_a_line_is_cut_as_a_taqti_is_written(
    engine: ScansionEngine, line: str, syllables: str
) -> None:
    assert "|".join(" ".join(word) for word in spoken(engine, line)) == syllables


def test_a_letter_with_tashdid_is_heard_twice(engine: ScansionEngine) -> None:
    assert spoken(engine, "شدّتِ غم")[0] == ("شد", "د", "تِ")


def test_a_waw_e_atf_takes_the_last_letter_of_its_word(engine: ScansionEngine) -> None:
    words = spoken(engine, "گل و بلبل کی شب و روز")
    assert words[:3] == [("گ", "ل و"), (), ("بل", "بل")]


def test_a_word_joined_to_an_alif_gives_it_its_last_letter(engine: ScansionEngine) -> None:
    assert spoken(engine, "ہم اس کے ہیں ہمارا پوچھنا کیا")[:2] == [("ہ",), ("مس",)]


@pytest.mark.parametrize(
    ("line", "heard"),
    [
        (
            "گل و بلبل کی شب و روز",
            [("ل و", "waw-e-atf"), ("کی", "isqat-e-harf"), ("ب و", "waw-e-atf")],
        ),
        ("ہم اس کے ہیں ہمارا پوچھنا کیا", [("مس", "word-grafting")]),
        ("شدّتِ غم", [("تِ", "izafat")]),
    ],
)
def test_a_license_is_heard_in_its_own_syllable(
    engine: ScansionEngine, line: str, heard: list[tuple[str, str]]
) -> None:
    result = engine.scan(line, ScoringConfig())
    found = syllables_of(result.line, result.candidates[0])
    assert [(text, kind.value) for word in found for text, kinds in word for kind in kinds] == heard


def test_an_alif_that_takes_a_letter_is_not_written(engine: ScansionEngine) -> None:
    words = spoken(engine, "پھر اس انداز سے بہار آئی")
    assert words == [("پھر",), ("ا",), ("سن", "دا", "ز"), ("سے",), ("ب", "ہا"), ("را", "ئی")]
