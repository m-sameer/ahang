"""The eval script: v2 results are compared by meter slug, not display name."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import eval_golden  # noqa: E402


@pytest.fixture(scope="module")
def v2() -> eval_golden.V2Engine:
    return eval_golden.V2Engine()


def test_names_and_ids_resolve_to_one_slug(v2: eval_golden.V2Engine) -> None:
    by_name = v2.expected_slugs({"expected_meter": "خفیف مسدس مخبون محذوف"})
    by_id = v2.expected_slugs({"expected_meter": "x", "expected_meter_id": 92})
    assert by_name == by_id == {"khafif_musaddas_makhbun_mahzuf"}


def test_v2_report_counts_the_verified_lines(
    v2: eval_golden.V2Engine, golden: list[dict[str, Any]]
) -> None:
    entries = [e for e in golden if e["status"] == "verified"]
    report = eval_golden.evaluate_v2(v2, entries, [])
    dominant = report["meter_accuracy_dominant"]
    assert (dominant["ok"], dominant["total"]) == (21, 22)
    assert [m["key"] for m in report["misses"]] == ["golden|12"]


def test_agreement_with_legacy_is_measured_on_matched_lines(
    v2: eval_golden.V2Engine, baseline: list[dict[str, Any]]
) -> None:
    report = eval_golden.evaluate_v2(v2, [], baseline[:50])
    corpus = report["corpus"]
    assert corpus["lines"] == 50
    assert 0 < corpus["same_dominant"]["ok"] <= corpus["legacy_among_exact"]["ok"]
    assert corpus["legacy_among_exact"]["ok"] <= corpus["same_dominant"]["total"] <= 50


def test_fail_under_applies_to_v2() -> None:
    run = subprocess.run(
        [sys.executable, "scripts/eval_golden.py", "--engine", "v2", "--no-corpus",
         "--fail-under", "0.99"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 1, run.stderr
    assert "golden|12" in run.stdout
