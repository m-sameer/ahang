#!/usr/bin/env python3
"""Evaluate the v2 golden set.

Compares ``tests/golden/baseline.jsonl`` (legacy-engine output, produced by
``scripts/export_legacy_baseline.py``) against ``tests/golden/verified.jsonl``
(hand-audited truth).  Only entries with ``status == "verified"`` count
toward accuracy; ``candidate`` entries are reported as pending.

Metrics:
  * meter accuracy (dominant)  — dominant candidate matches the expected meter
  * meter accuracy (candidate) — the expected meter appears in candidates[]
  * foot alignment             — position-wise feet agreement (entries with
                                 ``expected_feet`` only)
  * ms/line                    — mean / median / p95 engine time from the
                                 baseline (cold engine, per-line instance)

Usage:
    uv run python scripts/eval_golden.py
    uv run python scripts/eval_golden.py --json
    uv run python scripts/eval_golden.py --fail-under 0.9
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BASELINE = PROJECT_ROOT / "tests" / "golden" / "baseline.jsonl"
VERIFIED = PROJECT_ROOT / "tests" / "golden" / "verified.jsonl"


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.is_file():
        return []
    rows: list[dict[str, Any]] = []
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                rows.append(json.loads(line))
    return rows


def dominant_candidate(rec: dict[str, Any]) -> dict[str, Any] | None:
    for c in rec.get("candidates", []):
        if c.get("is_default"):
            return c
    return None


def meter_matches(entry: dict[str, Any], cand: dict[str, Any] | None) -> bool:
    if cand is None:
        return False
    if entry.get("expected_meter_id") is not None:
        return cand.get("meter_id") == entry["expected_meter_id"]
    return cand.get("meter_name") == entry.get("expected_meter")


def pct(num: int, den: int) -> float:
    return (100.0 * num / den) if den else 0.0


def p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, round(0.95 * (len(ordered) - 1)))
    return ordered[idx]


def evaluate(baseline: dict[str, dict[str, Any]], entries: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(entries)
    dom_ok = 0
    cand_ok = 0
    feet_pos_total = 0
    feet_pos_ok = 0
    no_baseline = 0

    for entry in entries:
        rec = baseline.get(str(entry.get("key", "")))
        if rec is None:
            no_baseline += 1
            continue
        dom = dominant_candidate(rec)
        if meter_matches(entry, dom):
            dom_ok += 1
        if any(meter_matches(entry, c) for c in rec.get("candidates", [])):
            cand_ok += 1
        expected_feet = (entry.get("expected_feet") or "").strip()
        if expected_feet and dom is not None:
            exp = expected_feet.split()
            act = (dom.get("feet") or "").split()
            for i, tok in enumerate(exp):
                feet_pos_total += 1
                if i < len(act) and act[i] == tok:
                    feet_pos_ok += 1

    ms_values = [float(r["ms"]) for r in baseline.values() if "ms" in r]
    ms_mean = sum(ms_values) / len(ms_values) if ms_values else 0.0
    ms_sorted = sorted(ms_values)
    ms_median = ms_sorted[len(ms_sorted) // 2] if ms_sorted else 0.0

    return {
        "baseline_rows": len(baseline),
        "verified": n,
        "meter_accuracy_dominant": {"ok": dom_ok, "total": n, "pct": pct(dom_ok, n)},
        "meter_accuracy_candidate": {"ok": cand_ok, "total": n, "pct": pct(cand_ok, n)},
        "foot_alignment": {
            "positions_ok": feet_pos_ok,
            "positions_total": feet_pos_total,
            "pct": pct(feet_pos_ok, feet_pos_total),
        },
        "missing_baseline_rows": no_baseline,
        "ms_per_line": {
            "mean": round(ms_mean, 1),
            "median": round(ms_median, 1),
            "p95": round(p95(ms_values), 1),
        },
    }


def main() -> None:
    ap = argparse.ArgumentParser(description="Evaluate the v2 golden set.")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument(
        "--fail-under",
        type=float,
        default=0.0,
        help="exit 1 if dominant meter accuracy is below this (0..1)",
    )
    args = ap.parse_args()

    verified = load_jsonl(VERIFIED)
    entries = [e for e in verified if e.get("status") == "verified"]
    pending = len(verified) - len(entries)
    baseline_rows = load_jsonl(BASELINE)
    baseline = {str(r["key"]): r for r in baseline_rows if "key" in r}

    if not baseline:
        msg = "baseline.jsonl missing/empty — run scripts/export_legacy_baseline.py first"
        if args.json:
            print(json.dumps({"error": msg}, ensure_ascii=False))
        else:
            print(f"== aruuz-nigar v2 golden eval ==\n{msg}")
        raise SystemExit(1 if entries else 0)

    report = evaluate(baseline, entries)
    report["pending_candidates"] = pending

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("== aruuz-nigar v2 golden eval ==")
        print(f"baseline rows: {report['baseline_rows']}")
        print(f"verified: {report['verified']}   pending candidates: {pending}")
        dom = report["meter_accuracy_dominant"]
        cand = report["meter_accuracy_candidate"]
        print(
            "meter accuracy (dominant):  "
            f"{dom['ok']}/{dom['total']} ({dom['pct']:.1f}%)"
        )
        print(
            "meter accuracy (candidate): "
            f"{cand['ok']}/{cand['total']} ({cand['pct']:.1f}%)"
        )
        fa = report["foot_alignment"]
        if fa["positions_total"]:
            print(
                "foot alignment:               "
                f"{fa['positions_ok']}/{fa['positions_total']} ({fa['pct']:.1f}%)"
            )
        else:
            print("foot alignment:               (no verified entries carry expected_feet yet)")
        if report["missing_baseline_rows"]:
            print(f"missing baseline rows:        {report['missing_baseline_rows']}")
        ms = report["ms_per_line"]
        print(
            "ms/line (baseline):         "
            f"mean {ms['mean']} | median {ms['median']} | p95 {ms['p95']}"
        )

    if entries and report["meter_accuracy_dominant"]["pct"] / 100.0 < args.fail_under:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
