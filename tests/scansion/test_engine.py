"""Matcher + engine: golden lines, explainability, near misses, whole poems."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from aruuz.core import (
    WEIGHT_FLEX,
    WEIGHT_LONG,
    WEIGHT_SHORT,
    DivergenceKind,
    LicenseKind,
    MeterCategory,
    MeterMatcher,
    ScanResult,
    ScansionEngine,
    ScoringConfig,
)
from aruuz.scansion.compose import ScansionStack, build_stack
from aruuz.scansion.taqti import split_feet

DATA = Path(__file__).resolve().parents[2] / "data"
CONFIG = ScoringConfig()
KHAFIF = "khafif_musaddas_makhbun_mahzuf"
AAH = "آہ کو چاہیے اک عمر اثر ہونے تک"
KAUN = "کون جیتا ہے تری زلف کے سر ہونے تک"
RAMAL = "ramal_musamman_makhbun_mahzuf"
NEAR_MISS = "ہزاروں خواہشیں ایسی کہ ہر خواہش پہ دم"  # the last word is missing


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
        if entry["status"] != "verified":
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


def test_legacy_miss_is_fixed_by_a_named_license(stack: ScansionStack) -> None:
    result = scan(stack, AAH)  # C-14
    assert result.dominant is not None and result.dominant.meter.slug == RAMAL
    # The final vowel of a word that no dictionary has is flexible (C-23).
    weakened = [u for u in result.licenses if u.kind is LicenseKind.ISQAT_E_HARF]
    assert [result.line.raw[u.span.start : u.span.end] for u in weakened] == ["ے"]
    assert result.line.words[weakened[0].word_index].surface == "چاہیے"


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
    result = scan(stack, NEAR_MISS)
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
    scores = [c.score for c in scan(stack, NEAR_MISS, replace(CONFIG, top_k=10)).candidates]
    assert scores == sorted(scores, reverse=True)


def test_edit_distance_limit_is_respected(stack: ScansionStack) -> None:
    raw = NEAR_MISS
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
    together = stack.engine.scan_lines([KAUN, NEAR_MISS, ""], CONFIG)
    assert [r.dominant is not None for r in together] == [True, False, False]


def test_categories_reachable(stack: ScansionStack, golden: list[dict[str, Any]]) -> None:
    found = {
        d.meter.category for e in golden if (d := scan(stack, e["raw"]).dominant) is not None
    }
    assert found == set(MeterCategory)


# --- weights of each word ----------------------------------------------------


def test_word_weights_spell_out_the_matched_meter(
    stack: ScansionStack, golden: list[dict[str, Any]]
) -> None:
    for entry in golden:
        result = scan(stack, entry["raw"])
        for candidate in result.candidates:
            assert len(candidate.word_weights) == len(result.line.words)
            if candidate.divergences:
                continue
            line = [w for word in candidate.word_weights for w in word]
            assert WEIGHT_FLEX not in line
            feet = split_feet(candidate, stack.registry.rukn_weights)
            assert [w for foot in feet for w in foot] == line, entry["raw"]


def test_word_weights_show_the_reading_that_was_used(stack: ScansionStack) -> None:
    result = scan(stack, AAH)
    assert result.dominant is not None
    by_word = dict(
        zip([w.surface for w in result.line.words], result.dominant.word_weights, strict=True)
    )
    assert by_word["آہ"] == (WEIGHT_LONG, WEIGHT_SHORT)
    assert by_word["چاہیے"] == (WEIGHT_LONG, WEIGHT_SHORT, WEIGHT_SHORT)


def test_word_weights_of_a_near_miss_agree_with_its_divergences(stack: ScansionStack) -> None:
    result = scan(stack, NEAR_MISS)
    assert result.dominant is None
    for candidate in result.candidates:
        words = candidate.word_weights
        assert len(words) == len(result.line.words)
        line = [(w, i) for i, word in enumerate(words) for w in word]
        assert WEIGHT_FLEX not in [w for w, _ in line]
        for d in candidate.divergences:
            if d.kind is not DivergenceKind.MISSING_SYLLABLE:
                weight, word = line[d.position]
                assert (word, weight) == (d.word_index, d.actual or weight)


# --- medial noon-e-ghunna ----------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "slug"),
    [
        ("آگ بھڑکی مینہ اگر دم بھر کھلا", "ramal_musaddas_mahzuf"),
        ("اس موج کے ماتم میں روتی ہے بھنور کی آنکھ", "hazaj_musamman_akhrab_salim"),
        ("ہمارے اشک تری عاقبت سنوار چلے", "mujtathth_musamman_makhbun_mahzuf"),
        ("شہری سے کر سکے ہے کہیں بھی گنوار بات", "mudari_musamman_akhrab_makfuf_mahzuf"),
        ("ہے جوانی خود جوانی کا سنگار", "ramal_musaddas_mahzuf"),
    ],
)
def test_lines_that_need_a_weightless_noon(stack: ScansionStack, raw: str, slug: str) -> None:
    dominant = scan(stack, raw).dominant
    assert dominant is not None
    assert dominant.meter.slug == slug


def test_a_nasalized_unknown_word_names_its_license(stack: ScansionStack) -> None:
    raw = "ہمارے اشک تری عاقبت سنواریں گے"
    dominant = scan(stack, raw).dominant
    assert dominant is not None
    (used,) = [u for u in dominant.licenses if u.kind is LicenseKind.NUN_E_GHUNNA]
    assert raw[used.span.start : used.span.end] == "ن"
    assert raw.split()[used.word_index] == "سنواریں"


def test_a_line_alone_is_read_as_a_poem_of_one_line() -> None:
    """آخر اس درد کی دوا کیا ہے fits several meters; whole poems are written in khafif."""
    stack = build_stack(Path(__file__).resolve().parents[2] / "data")
    config = ScoringConfig()
    line = "آخر اس درد کی دوا کیا ہے"
    alone = stack.engine.scan(line, config)
    assert alone == stack.engine.scan_lines([line], config)[0]
    assert alone.dominant is not None
    assert alone.dominant.meter.slug == "khafif_musaddas_makhbun_mahzuf"


AMBIGUOUS = "وحشتِ خوابِ عدم شورِ تماشا ہے اسد"  # ramal, mahzuf or makhbun mahzuf


def test_a_line_that_fits_two_classical_meters_names_both(stack: ScansionStack) -> None:
    result = stack.engine.scan(AMBIGUOUS, CONFIG)
    assert result.is_ambiguous
    assert "ramal_musamman_makhbun_mahzuf" in {m.slug for m in result.rivals}
    assert result.dominant is not None and result.dominant.meter not in result.rivals


def test_rivals_are_not_cut_off_with_the_candidates(stack: ScansionStack) -> None:
    all_of_them = stack.engine.scan(AMBIGUOUS, CONFIG).rivals
    assert stack.engine.scan(AMBIGUOUS, replace(CONFIG, top_k=1)).rivals == all_of_them


def test_the_poem_settles_an_ambiguous_line(stack: ScansionStack) -> None:
    poem = [AMBIGUOUS, "نقش فریادی ہے کس کی شوخیِ تحریر کا"]  # fits only one of the two
    results = stack.engine.scan_lines(poem, CONFIG)
    assert not any(r.is_ambiguous for r in results)


def test_two_names_for_the_same_weights_are_no_rivals(stack: ScansionStack) -> None:
    result = stack.engine.scan("میں اور بزمِ مے سے یوں تشنہ کام آؤں", CONFIG)
    same = "ramal_musamman_mashkul_musakkan"
    assert result.dominant is not None
    fitting = stack.engine.scan(result.line.raw, replace(CONFIG, top_k=50)).candidates
    weights = {c.meter.slug: c.word_weights for c in fitting}
    assert weights[same] == result.dominant.word_weights
    assert same not in {m.slug for m in result.rivals}


def test_a_line_without_a_meter_is_not_ambiguous(stack: ScansionStack) -> None:
    assert not stack.engine.scan("یہ تو بس نثر کا ایک عام سا جملہ ہے جناب", CONFIG).is_ambiguous
