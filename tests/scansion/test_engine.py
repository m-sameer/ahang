"""Matcher + engine: golden lines, explainability, near misses, whole poems."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from aruuz.core import (
    DivergenceKind,
    LicenseKind,
    MeterCategory,
    MeterMatcher,
    ScanResult,
    ScansionEngine,
    ScoringConfig,
)
from aruuz.scansion.compose import ScansionStack, build_stack

DATA = Path(__file__).resolve().parents[2] / "data"
CONFIG = ScoringConfig()
KHAFIF = "khafif_musaddas_makhbun_mahzuf"
AAH = "آہ کو چاہیے اک عمر اثر ہونے تک"
KAUN = "کون جیتا ہے تری زلف کے سر ہونے تک"
RAMAL = "ramal_musamman_makhbun_mahzuf"

# Verified lines that a later ruling puts out of reach: the final ye of چاہیے
# would have to be short before alif, which the user ruled illegal (C-14).
RULED_OUT = {"golden|12"}


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(DATA)


def scan(stack: ScansionStack, raw: str, config: ScoringConfig = CONFIG) -> ScanResult:
    return stack.engine.scan(raw, config)


def urdu_feet(stack: ScansionStack, feet: Sequence[str]) -> str:
    return " ".join(stack.registry.rukn_names[f] for f in feet)


def test_implement_the_ports(stack: ScansionStack) -> None:
    assert isinstance(stack.engine, ScansionEngine)
    assert isinstance(stack.matcher, MeterMatcher)


# --- golden set --------------------------------------------------------------


def test_every_verified_line_gets_its_meter_and_feet(
    stack: ScansionStack, golden: list[dict[str, Any]]
) -> None:
    wrong: list[str] = []
    for entry in golden:
        if entry["status"] != "verified" or entry["key"] in RULED_OUT:
            continue
        dominant = scan(stack, entry["raw"]).dominant
        expected = {m.slug for m in stack.registry.by_legacy_name(entry["expected_meter"])}
        assert expected, entry["expected_meter"]
        if dominant is None or dominant.meter.slug not in expected:
            wrong.append(f"{entry['key']}: {dominant and dominant.meter.slug}")
        elif entry["expected_feet"] and (
            urdu_feet(stack, dominant.feet_found) != entry["expected_feet"]
        ):
            wrong.append(f"{entry['key']}: {urdu_feet(stack, dominant.feet_found)}")
    assert not wrong


def test_ruled_out_line_has_no_meter_but_shows_where_it_breaks(stack: ScansionStack) -> None:
    result = scan(stack, AAH)
    assert result.dominant is None
    nearest = result.candidates[0]
    assert nearest.meter.slug == RAMAL
    (divergence,) = nearest.divergences
    assert result.line.words[divergence.word_index].surface == "چاہیے"


def test_khafif_reports_the_feet_actually_found(stack: ScansionStack) -> None:
    first = scan(stack, "دم اندھیرے میں گھٹ رہا ہے خمارؔ").dominant
    second = scan(stack, "اور چاروں طرف اجالا ہے").dominant
    assert first is not None and second is not None
    assert first.meter == second.meter
    assert (first.feet_found[-1], second.feet_found[-1]) == ("faʿilun", "faʿlun")


# --- explainability ----------------------------------------------------------


def test_candidates_are_ranked_and_capped(stack: ScansionStack) -> None:
    raw = "دم اندھیرے میں گھٹ رہا ہے خمارؔ"
    result = scan(stack, raw)
    assert result.dominant is result.candidates[0]
    assert [c.rank for c in result.candidates] == list(range(1, len(result.candidates) + 1))
    assert len(result.candidates) == CONFIG.top_k
    assert len(scan(stack, raw, replace(CONFIG, top_k=1)).candidates) == 1


def test_exact_match_has_no_divergences(stack: ScansionStack) -> None:
    dominant = scan(stack, KAUN).dominant
    assert dominant is not None
    assert dominant.divergences == ()
    assert dominant.matched_feet == dominant.total_feet == 4


def test_every_license_span_lies_in_its_line(
    stack: ScansionStack, golden: list[dict[str, Any]]
) -> None:
    for entry in golden:
        result = scan(stack, entry["raw"])
        for candidate in result.candidates:
            for used in candidate.licenses:
                assert 0 <= used.word_index < len(result.line.words)
                assert 0 <= used.span.start < used.span.end <= len(result.line.raw)


def test_lineage_is_available(stack: ScansionStack) -> None:
    result = scan(stack, KAUN)
    assert "khabn" in [s.zihafat for s in result.meter_lineage()]


# --- scoring is driven by ScoringConfig --------------------------------------


def test_priors_can_reorder_equal_matches(stack: ScansionStack) -> None:
    raw = KAUN
    slugs = [c.meter.slug for c in scan(stack, raw).candidates]
    assert len(slugs) > 1
    config = replace(CONFIG, meter_priors={slugs[1]: 1.0})
    dominant = scan(stack, raw, config).dominant
    assert dominant is not None and dominant.meter.slug == slugs[1]


def test_license_penalties_lower_the_score(stack: ScansionStack) -> None:
    config = replace(CONFIG, license_penalties={LicenseKind.ISQAT_E_HARF: 0.25})
    plain, costed = scan(stack, KAUN).dominant, scan(stack, KAUN, config).dominant
    assert plain is not None and costed is not None
    shortened = sum(u.kind is LicenseKind.ISQAT_E_HARF for u in costed.licenses)
    assert shortened > 0
    assert costed.score == pytest.approx(plain.score - 0.25 * shortened)


# --- lines that fit no meter -------------------------------------------------


def test_near_miss_has_no_dominant_but_explains_itself(stack: ScansionStack) -> None:
    # the last word is missing from a hazaj musamman salim line
    result = scan(stack, "ہزاروں خواہشیں ایسی کہ ہر خواہش پہ دم")
    assert result.dominant is None
    assert result.candidates
    best = result.candidates[0]
    assert best.divergences
    assert best.matched_feet < best.total_feet
    kinds = {d.kind for c in result.candidates for d in c.divergences}
    assert kinds <= {
        DivergenceKind.MISSING_SYLLABLE,
        DivergenceKind.EXTRA_SYLLABLE,
        DivergenceKind.SYLLABLE_MISMATCH,
    }


def test_near_misses_are_ranked_by_score(stack: ScansionStack) -> None:
    scores = [c.score for c in scan(stack, AAH, replace(CONFIG, top_k=10)).candidates]
    assert scores == sorted(scores, reverse=True)


def test_edit_distance_limit_is_respected(stack: ScansionStack) -> None:
    raw = "ہزاروں خواہشیں ایسی کہ ہر خواہش پہ دم"
    assert scan(stack, raw, replace(CONFIG, max_edit_distance=0)).candidates == ()


@pytest.mark.parametrize("raw", ["", "  ", "۔"])
def test_wordless_line_gives_an_empty_result(stack: ScansionStack, raw: str) -> None:
    result = scan(stack, raw)
    assert (result.readings, result.dominant, result.candidates) == ((), None, ())


def test_single_word_does_not_crash(stack: ScansionStack) -> None:
    assert scan(stack, "دل").dominant is None


# --- whole poems -------------------------------------------------------------


def test_poem_resolves_an_ambiguous_line(stack: ScansionStack) -> None:
    # With a prior, KAUN alone goes to another meter; the other lines do not fit it.
    poem = [KAUN, "دام ہر موج میں ہے حلقۂ صد کام نہنگ", "ہم نے مانا کہ تغافل نہ کرو گے لیکن"]
    other = scan(stack, KAUN).candidates[1].meter.slug
    config = replace(CONFIG, meter_priors={other: 0.5}, top_k=1)
    alone = scan(stack, KAUN, config).dominant
    assert alone is not None and alone.meter.slug == other
    together = stack.engine.scan_lines(poem, config)
    assert [r.line.raw for r in together] == poem
    assert [r.dominant and r.dominant.meter.slug for r in together] == [RAMAL] * 3
    assert all(len(r.candidates) == 1 and r.candidates[0].rank == 1 for r in together)


def test_poem_keeps_lines_that_do_not_fit(stack: ScansionStack) -> None:
    together = stack.engine.scan_lines([KAUN, AAH, ""], CONFIG)
    assert [r.dominant is not None for r in together] == [True, False, False]


def test_categories_reachable(stack: ScansionStack, golden: list[dict[str, Any]]) -> None:
    found = {
        d.meter.category for e in golden if (d := scan(stack, e["raw"]).dominant) is not None
    }
    assert found == set(MeterCategory)
