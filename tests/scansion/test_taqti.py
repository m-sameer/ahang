"""Splitting a matched line into feet, and the bahr of a whole poem."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from aruuz.core import ScanResult, ScoringConfig
from aruuz.scansion.compose import ScansionStack, build_stack
from aruuz.scansion.taqti import follows, poem_meter, shikast_e_narawa, split_feet

DATA = Path(__file__).resolve().parents[2] / "data"
CONFIG = ScoringConfig()
GHAZAL = [
    "آہ کو چاہیے اک عمر اثر ہونے تک",
    "کون جیتا ہے تری زلف کے سر ہونے تک",
]
OTHER = "نقش فریادی ہے کس کی شوخیٔ تحریر کا"
AT_THE_BREAK = "اگر اور جیتے رہتے یہی انتظار ہوتا"


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(DATA)


def feet_of(stack: ScansionStack, raw: str) -> tuple[tuple[int, ...], ...]:
    dominant = stack.engine.scan(raw, CONFIG).dominant
    assert dominant is not None
    return split_feet(dominant, stack.registry.rukn_weights)


def test_an_exact_line_splits_into_the_feet_of_its_meter(stack: ScansionStack) -> None:
    assert feet_of(stack, GHAZAL[0]) == ((2, 1, 2, 2), (1, 1, 2, 2), (1, 1, 2, 2), (2, 2))


def test_an_extra_short_stays_with_the_foot_it_follows(stack: ScansionStack) -> None:
    # The noon of the final word is extra: it has no foot of its own.
    assert feet_of(stack, "ہے خبر گرم ان کے آنے کی یار")[-1][-1] == 1
    assert [len(f) for f in feet_of(stack, AT_THE_BREAK)] == [4, 4, 4, 4]


def test_a_near_miss_cannot_be_split(stack: ScansionStack) -> None:
    result = stack.engine.scan("ہزاروں خواہشیں ایسی کہ ہر خواہش پہ دم", CONFIG)
    with pytest.raises(ValueError, match="exact"):
        split_feet(result.candidates[0], stack.registry.rukn_weights)


def scan_poem(stack: ScansionStack, lines: list[str]) -> tuple[ScanResult, ...]:
    return stack.engine.scan_lines(lines, CONFIG)


def test_poem_meter_is_the_one_most_lines_follow(stack: ScansionStack) -> None:
    results = scan_poem(stack, [OTHER, *GHAZAL])
    meter = poem_meter(results)
    assert meter is not None
    assert meter.slug == "ramal_musamman_makhbun_mahzuf"
    assert [follows(r, meter) for r in results] == [False, True, True]


def test_a_poem_without_any_match_has_no_meter(stack: ScansionStack) -> None:
    assert poem_meter(()) is None
    assert poem_meter(scan_poem(stack, [""])) is None


def test_the_rubai_patterns_count_as_one_meter(stack: ScansionStack) -> None:
    rubai = [m for m in stack.registry.meters() if m.category == "rubai"]
    result = scan_poem(stack, [GHAZAL[0]])[0]
    assert result.dominant is not None
    line = replace(result, dominant=replace(result.dominant, meter=rubai[0]))
    assert follows(line, rubai[1])
    assert not follows(result, rubai[1])


@pytest.mark.parametrize(
    ("raw", "word"),
    [
        ("مانندِ عندلیبِ گم کردہ آشیاں ہو", "عندلیبِ"),
        ("مدت ہوئی ہے یار کو مہماں کیے ہوئے", None),  # one meter without halves
        (AT_THE_BREAK, None),
    ],
)
def test_shikast_e_narawa(stack: ScansionStack, raw: str, word: str | None) -> None:
    result = stack.engine.scan(raw, CONFIG)
    assert result.dominant is not None
    at = shikast_e_narawa(result.dominant, stack.registry.rukn_weights)
    assert (result.line.words[at].surface if at is not None else None) == word
