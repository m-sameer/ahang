"""The eval script: v2 results are compared by meter slug, not display name."""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest

from aruuz.adapters.bootstrap import build_services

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
    assert (dominant["ok"], dominant["total"]) == (22, 22)
    assert report["misses"] == []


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
         "--fail-under", "1.01"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=False,
    )
    assert run.returncode == 1, run.stderr
    assert "22/22" in run.stdout


# --- the Pritchett set ----------------------------------------------------------


def test_the_pritchett_set_is_locked() -> None:
    """The user's golden data: a change must be the user's, with a new checksum here."""
    body = (ROOT / "tests" / "golden" / "pritchett.jsonl").read_bytes()
    assert hashlib.sha256(body).hexdigest() == (
        "b4aa1d9858f4784d9177c3f755701dc83531579bae341c40876d0f394c3fba06"
    )


def test_the_qafiya_set_is_locked() -> None:
    body = (ROOT / "tests" / "golden" / "qafiya.jsonl").read_bytes()
    assert hashlib.sha256(body).hexdigest() == (
        "5750c21975d4371adc8f06bd7185a03eca3a2bf72cb29c1152024d8f512be6ff"
    )


def test_the_edit_hook_guards_the_golden_files() -> None:
    golden = ("tests/golden/pritchett.jsonl", "tests/golden/qafiya.jsonl")
    for name in (*golden, "src/aruuz/core/models.py"):
        run = subprocess.run(
            [sys.executable, str(ROOT / ".claude/hooks/lock-contracts.py")],
            input=json.dumps({"tool_input": {"file_path": str(ROOT / name)}}),
            env={"CLAUDE_PROJECT_DIR": str(ROOT)},
            capture_output=True,
            text=True,
            check=False,
        )
        assert run.returncode == 2, name


def test_the_ghazal_can_correct_a_line_read_alone(tmp_path: Path) -> None:
    first = eval_golden.PRITCHETT.read_text(encoding="utf-8").splitlines()[:20]
    path = tmp_path / "part.jsonl"
    path.write_text("\n".join(first), encoding="utf-8")
    report = eval_golden.evaluate_sourced(build_services(ROOT / "data"), path)
    alone, together = report["line_alone"], report["whole_ghazal"]
    assert alone["total"] == together["total"] == 20
    assert alone["ok"] <= together["ok"]
    assert sum(m["total"] for m in report["by_meter"]) == 20
    assert len(report["misses"]) == report["no_meter"] + report["wrong_meter"]
