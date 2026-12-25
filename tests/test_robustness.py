"""Rulings, damaged lines, other spellings and the corpus diff."""

from __future__ import annotations

import json
import random
from dataclasses import replace
from pathlib import Path

import corpus_diff
import pytest
import robustness
from corpus_diff import Change, Reading
from robustness import DAMAGE, SPELLINGS, Damaged, GoodLine
from rulings import Ruling, is_held, load_rulings

from aruuz.adapters.bootstrap import Services, build_services
from aruuz.scansion.compose import ScansionStack, build_stack

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests" / "golden"
RULINGS = load_rulings(GOLDEN / "rulings.jsonl")
HAZAJ = "hazaj_musamman_salim"
LINE = "ہزاروں خواہشیں ایسی کہ ہر خواہش پہ دم نکلے"


@pytest.fixture(scope="module")
def services() -> Services:
    return build_services(ROOT / "data")


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(ROOT / "data")


@pytest.fixture(scope="module")
def good(services: Services, stack: ScansionStack) -> GoodLine:
    best = services.islah([LINE], HAZAJ, False).lines[0].result.dominant
    assert best is not None
    return GoodLine(tuple(LINE.split()), best.word_weights, stack.registry.by_slug(HAZAJ))


# --- rulings --------------------------------------------------------------------


@pytest.mark.parametrize("ruling", RULINGS, ids=lambda r: r.id)
def test_a_ruling_holds_unless_it_is_marked_failing(services: Services, ruling: Ruling) -> None:
    """If this fails for a row marked failing, the line is mended: take the mark off."""
    assert is_held(services, ruling) is not ruling.failing


def test_every_ruling_is_named_once() -> None:
    assert len({r.id for r in RULINGS}) == len(RULINGS) == 97


def test_the_right_meter_with_the_wrong_weights_is_not_enough(services: Services) -> None:
    ruling = Ruling("x", LINE, HAZAJ, (("خواہش", ("==",)),), False)
    assert is_held(services, ruling)
    assert not is_held(services, replace(ruling, words=(("خواہش", ("-=",)),)))


# --- damage ---------------------------------------------------------------------


def test_the_poets_own_line_is_never_called_broken(good: GoodLine, stack: ScansionStack) -> None:
    line = Damaged(good.words, good.weights, frozenset())
    assert not robustness.is_broken(line, stack.matcher.target([HAZAJ]))


@pytest.mark.parametrize("kind", ["word dropped", "word repeated", "word inserted"])
def test_one_word_more_or_less_breaks_the_meter(
    good: GoodLine, stack: ScansionStack, kind: str
) -> None:
    damaged = DAMAGE[kind](good, random.Random(1))
    assert abs(len(damaged.words) - len(good.words)) == 1
    assert len(damaged.words) == len(damaged.weights)
    assert robustness.is_broken(damaged, stack.matcher.target([HAZAJ]))


def test_a_final_vowel_is_no_proof(good: GoodLine, stack: ScansionStack) -> None:
    """A word whose vowel may be long or short proves nothing by its length."""
    i = good.words.index("ایسی")
    weights = (*good.weights[:i], (2, 1), *good.weights[i + 1 :])
    line = Damaged(good.words, weights, frozenset())
    assert not robustness.is_broken(line, stack.matcher.target([HAZAJ]))


def test_the_figures_are_the_same_each_time(services: Services, stack: ScansionStack) -> None:
    path = GOLDEN / "pritchett.jsonl"
    first = robustness.evaluate_robustness(services, stack, path, 40)
    assert first == robustness.evaluate_robustness(services, stack, path, 40)
    for found in first["damage"].values():
        assert found["accepted"]["ok"] <= found["accepted"]["total"]


def test_no_more_broken_lines_pass_than_on_record(
    services: Services, stack: ScansionStack
) -> None:
    """The guard against winning lines by letting everything pass."""
    record = json.loads((GOLDEN / "robustness.json").read_text(encoding="utf-8"))
    now = robustness.evaluate_robustness(services, stack, GOLDEN / "pritchett.jsonl")
    for kind, found in now["damage"].items():
        assert found["accepted"]["pct"] <= record["damage"][kind]["accepted"]["pct"], kind


# --- spelling -------------------------------------------------------------------


@pytest.mark.parametrize(
    "name",
    [
        pytest.param("arabic yeh", marks=pytest.mark.xfail(strict=True, reason="phase 2")),
        pytest.param("arabic kaf", marks=pytest.mark.xfail(strict=True, reason="phase 2")),
        pytest.param("arabic heh", marks=pytest.mark.xfail(strict=True, reason="phase 2")),
        pytest.param("decomposed", marks=pytest.mark.xfail(strict=True, reason="phase 2")),
    ],
)
def test_another_spelling_has_the_same_readings(services: Services, name: str) -> None:
    text = "کوئی آئینہ یہ مئے کہن"
    first = services.engine.scan(text, services.config).readings
    other = services.engine.scan(SPELLINGS[name](text), services.config).readings
    assert SPELLINGS[name](text) != text
    assert [(r.weights, r.alternatives) for r in other] == [
        (r.weights, r.alternatives) for r in first
    ]


# --- corpus diff ----------------------------------------------------------------


def _reading(in_poem: str | None, *expected: str, weights: str = "21") -> Reading:
    return Reading("a|1", "x", in_poem, in_poem, weights, expected)


@pytest.mark.parametrize(
    ("before", "after", "expected"),
    [
        (_reading("m"), _reading("m"), None),
        (_reading("m"), _reading(None), Change.LOST),
        (_reading(None), _reading("m"), Change.GAINED),
        (_reading("m"), _reading("n"), Change.METER),
        (_reading("m"), _reading("m", weights="12"), Change.WEIGHTS),
        (_reading("m"), replace(_reading("m"), alone="n"), Change.ALONE),
        (_reading("m", "m"), _reading("n", "m"), Change.BROKEN),
        (_reading(None, "m"), _reading("m", "m"), Change.MENDED),
        (_reading(None, "m"), _reading("n", "m"), Change.GAINED),
    ],
)
def test_what_changed(before: Reading, after: Reading, expected: Change | None) -> None:
    assert corpus_diff.change(before, after) is expected


def test_a_new_text_is_not_a_change_of_the_engine(tmp_path: Path) -> None:
    before = [_reading("m"), replace(_reading("m"), key="a|2")]
    path = tmp_path / "deep" / "before.jsonl"
    assert corpus_diff.save(path, before) == 2
    after = [before[0], replace(before[1], text="y", in_poem=None)]
    assert corpus_diff.compare(corpus_diff.load(path), after) == ({}, 1, 1)
