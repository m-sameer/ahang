"""Faults that the review of the robustness work found."""

from __future__ import annotations

from pathlib import Path
from time import perf_counter

import pytest

from aruuz.core import MeterCategory, ReadingSource, ScoringConfig
from aruuz.scansion.compose import ScansionStack, build_stack

CONFIG = ScoringConfig()


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(Path(__file__).resolve().parents[2] / "data")


@pytest.mark.parametrize("word", ["تا\u0654ثیر", "ت\u0623ثیر", "ما\u0654خذ", "م\u0623خذ"])
def test_a_hamza_on_alif_does_not_hide_a_known_word(stack: ScansionStack, word: str) -> None:
    plain = word.replace("ا\u0654", "ا").replace("\u0623", "ا")
    (found,) = stack.engine.scan(word, CONFIG).readings
    (known,) = stack.engine.scan(plain, CONFIG).readings
    assert found.source is ReadingSource.LEXICON
    assert (found.weights, found.alternatives) == (known.weights, known.alternatives)


@pytest.mark.parametrize(
    "word", ["\u200c".join(["بتپسا"] * 50), "بَ" + "تپسا" * 70], ids=["half-spaces", "marks"]
)
def test_an_endless_word_is_read_in_bounded_time(stack: ScansionStack, word: str) -> None:
    assert len(word) <= 300  # as long as a line may be
    start = perf_counter()
    (reading,) = stack.engine.scan(word, CONFIG).readings
    assert len(reading.alternatives) < 200
    assert perf_counter() - start < 5


@pytest.mark.parametrize(("shaped", "plain"), [("د\ufe77ل", "دَل"), ("دل\ufe50", "دل")])
def test_shaped_marks_and_commas_are_as_the_plain_ones(
    stack: ScansionStack, shaped: str, plain: str
) -> None:
    assert stack.engine.scan(shaped, CONFIG).line.text == plain


def test_rubai_patterns_are_no_rivals_of_each_other(stack: ScansionStack) -> None:
    """They may be mixed freely in one rubai, so they are one meter."""
    result = stack.engine.scan("شب زُلف و رُخِ عَرَق فِشاں کا غم تھا", CONFIG)
    assert result.dominant is not None
    assert result.dominant.meter.category is MeterCategory.RUBAI
    assert all(m.category is not MeterCategory.RUBAI for m in result.rivals)
