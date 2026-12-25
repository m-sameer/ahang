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

With ``--engine v2`` the v2 engine scans the verified lines and, unless
``--no-corpus``, two larger sets: the golden dataset
``tests/golden/pritchett.jsonl`` (Ghalib and Mir, with the meter Frances
Pritchett gives each ghazal; scored by line and by ghazal) and the baseline
corpus.  The rhyme engine is scored on ``tests/golden/qafiya.jsonl``, and islah
on lines of the Pritchett set that are damaged one word at a time.  The rulings of
the user (``tests/golden/rulings.jsonl``) are counted, and ``robustness.py`` measures
how many wrong lines pass; its figures stand beside those last recorded in
``tests/golden/robustness.json``.  ``--record`` writes the new ones there.
Meters are compared by meter slug, because the v2
registry unifies meters that legacy listed under several names.

Usage:
    uv run python scripts/eval_golden.py
    uv run python scripts/eval_golden.py --engine v2
    uv run python scripts/eval_golden.py --json
    uv run python scripts/eval_golden.py --engine v2 --record
    uv run python scripts/eval_golden.py --fail-under 0.9
"""

from __future__ import annotations

import argparse
import json
import random
import time
from pathlib import Path
from typing import Any

from robustness import evaluate_robustness
from rulings import evaluate_rulings, load_rulings

from aruuz.adapters.bootstrap import Services, build_services
from aruuz.adapters.golden import Outcome, load_golden, score, summarise
from aruuz.adapters.qafiya_golden import load_qafiya_cases, score_qafiya
from aruuz.core import MeterCategory, ScanResult, ScoringConfig
from aruuz.islah.data import IslahData, load_islah_data
from aruuz.islah.repairs import RepairKind, repairs
from aruuz.scansion.compose import build_stack
from aruuz.scansion.lexicon import SqliteLexicon

PROJECT_ROOT = Path(__file__).resolve().parent.parent
BASELINE = PROJECT_ROOT / "tests" / "golden" / "baseline.jsonl"
VERIFIED = PROJECT_ROOT / "tests" / "golden" / "verified.jsonl"
QAFIYA = PROJECT_ROOT / "tests" / "golden" / "qafiya.jsonl"
QAFIYA_BASELINE = PROJECT_ROOT / "tests" / "golden" / "qafiya_baseline.jsonl"
PRITCHETT = PROJECT_ROOT / "tests" / "golden" / "pritchett.jsonl"
RULINGS = PROJECT_ROOT / "tests" / "golden" / "rulings.jsonl"
ROBUSTNESS = PROJECT_ROOT / "tests" / "golden" / "robustness.json"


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


def ratio(ok: int, total: int) -> dict[str, Any]:
    return {"ok": ok, "total": total, "pct": pct(ok, total)}


class V2Engine:
    """The v2 stack plus the mapping from legacy names and ids to its slugs."""

    def __init__(self) -> None:
        self._stack = build_stack(PROJECT_ROOT / "data")
        self._config = ScoringConfig()
        self.times: list[float] = []  # ms per scanned line

    def scan(self, raw: str) -> ScanResult:
        start = time.perf_counter()
        result = self._stack.engine.scan(raw, self._config)
        self.times.append((time.perf_counter() - start) * 1000)
        return result

    def expected_slugs(self, entry: dict[str, Any]) -> set[str]:
        registry = self._stack.registry
        ident = entry.get("expected_meter_id")
        if ident is not None:
            return {m.slug for m in registry.by_legacy_id(ident)}
        return self.slugs_of(entry["expected_meter"])

    def slugs_of(self, legacy_name: str) -> set[str]:
        return {m.slug for m in self._stack.registry.by_legacy_name(legacy_name)}

    def urdu_feet(self, feet: tuple[str, ...]) -> list[str]:
        return [self._stack.registry.rukn_names[f] for f in feet]


def evaluate_v2(
    engine: V2Engine, entries: list[dict[str, Any]], corpus: list[dict[str, Any]]
) -> dict[str, Any]:
    dom_ok = cand_ok = feet_ok = feet_total = 0
    misses: list[dict[str, Any]] = []
    for entry in entries:
        result = engine.scan(entry["raw"])
        expected = engine.expected_slugs(entry)
        dominant = result.dominant
        if dominant is not None and dominant.meter.slug in expected:
            dom_ok += 1
        else:
            misses.append(
                {
                    "key": entry["key"],
                    "expected": sorted(expected),
                    "got": dominant.meter.slug if dominant else None,
                    "nearest": [c.meter.slug for c in result.candidates],
                }
            )
        cand_ok += any(not c.divergences and c.meter.slug in expected for c in result.candidates)
        wanted = (entry.get("expected_feet") or "").split()
        got = engine.urdu_feet(dominant.feet_found) if dominant else []
        feet_total += len(wanted)
        feet_ok += sum(a == b for a, b in zip(wanted, got, strict=False))

    v2_matched = legacy_matched = same = among = both = 0
    for row in corpus:
        result = engine.scan(row["raw"])
        v2_matched += result.dominant is not None
        legacy = engine.slugs_of(row["dominant"] or "")
        if not legacy:
            continue
        legacy_matched += 1
        both += result.dominant is not None
        same += result.dominant is not None and result.dominant.meter.slug in legacy
        among += any(not c.divergences and c.meter.slug in legacy for c in result.candidates)

    times = sorted(engine.times)
    return {
        "verified": len(entries),
        "meter_accuracy_dominant": ratio(dom_ok, len(entries)),
        "meter_accuracy_candidate": ratio(cand_ok, len(entries)),
        "foot_alignment": ratio(feet_ok, feet_total),
        "misses": misses,
        "corpus": {
            "lines": len(corpus),
            "v2_matched": ratio(v2_matched, len(corpus)),
            "legacy_matched": ratio(legacy_matched, len(corpus)),
            "matched_by_both": ratio(both, legacy_matched),
            "same_dominant": ratio(same, legacy_matched),
            "legacy_among_exact": ratio(among, legacy_matched),
        },
        "ms_per_line": {
            "mean": round(sum(times) / len(times), 2) if times else 0.0,
            "median": round(times[len(times) // 2], 2) if times else 0.0,
            "p95": round(p95(times), 2),
        },
    }


def evaluate_sourced(services: Services, path: Path) -> dict[str, Any]:
    """Score the Pritchett set, exactly as the web page about it does."""
    records = [r for ghazal in score(services, load_golden(path, services)) for r in ghazal]
    found = summarise(records)
    return {
        "line_alone": ratio(found.right, found.lines),
        "line_candidate": ratio(found.offered, found.lines),
        "whole_ghazal": ratio(found.right_in_ghazal, found.lines),
        "no_meter": found.outcomes[Outcome.NONE],
        "wrong_meter": found.outcomes[Outcome.WRONG],
        "by_meter": [
            {"meter": m.meter.name_urdu, **ratio(m.right, m.lines)} for m in found.meters
        ],
        "misses": [
            {
                "ghazal": f"{r.line.poet}|{r.line.ghazal}",
                "line": r.line.number,
                "raw": r.line.text,
                "got": r.current.slug if r.current else None,
                "expected": sorted(m.slug for m in r.line.expected),
            }
            for r in records
            if r.outcome is not Outcome.RIGHT
        ],
    }


def evaluate_qafiya(services: Services) -> dict[str, Any]:
    cases = load_qafiya_cases(QAFIYA, QAFIYA_BASELINE)
    start = time.perf_counter()
    found = score_qafiya(services.qafiya_of_lines, cases)
    elapsed = (time.perf_counter() - start) * 1000
    return {
        "radif": ratio(found.radif, found.ghazals),
        "qafiya_word": ratio(found.qafiyas, found.lines),
        "vowel": ratio(found.vowels_right, found.vowels),
        "accepted": ratio(found.accepted, found.ghazals),
        "legacy_accepted": ratio(found.legacy_accepted, found.both),
        "ms_per_line": round(elapsed / found.lines, 2) if found.lines else 0.0,
        "misses": [
            {
                "ghazal": f"{m.case.poet}|{m.case.ghazal}",
                "radif": m.radif,
                "faults": [f"{kind.value}: {words}" for kind, words in m.faults],
            }
            for m in found.misses
        ],
    }


def _damaged(
    text: str, kind: RepairKind, lexicon: SqliteLexicon, data: IslahData, pick: random.Random
) -> str | None:
    """``text`` with one change that a repair of this kind undoes."""
    if kind is RepairKind.DROP:
        words = text.split()
        words.insert(pick.randrange(len(words)), pick.choice(sorted(data.spare)))
        return " ".join(words)
    changes = [
        r.text
        for r in repairs(text, lexicon, data)
        if r.kind is kind and (kind is not RepairKind.IZAFAT or len(r.after) < len(r.before))
    ]
    return pick.choice(changes) if changes else None


def evaluate_islah(services: Services, path: Path, wanted: int = 200) -> dict[str, Any]:
    """Break good lines in each of the ways islah mends, and see whether the
    poet's own line is among the suggestions.  Real drafts are harder."""
    folder = PROJECT_ROOT / "data"
    data, lexicon = load_islah_data(folder), SqliteLexicon(folder / "aruuz_nigar.db")
    pick = random.Random(1)
    pool = [
        x
        for x in load_golden(path, services)
        if x.expected[0].category is MeterCategory.REGULAR
        and services.islah([x.text], x.expected[0].slug, False).lines[0].fits
    ]
    pick.shuffle(pool)
    report: dict[str, Any] = {}
    for kind in RepairKind:
        found, shown, times = 0, 0, []
        for line in pool:
            if len(times) == wanted:
                break
            broken = _damaged(line.text, kind, lexicon, data, pick)
            if broken is None:
                continue
            start = time.perf_counter()
            (review,) = services.islah([broken], line.expected[0].slug, True).lines
            if review.fits and not review.suggestions:
                continue  # still in the meter as it stands
            times.append((time.perf_counter() - start) * 1000)
            offered = [s.text for s in review.suggestions]
            found += line.text in offered
            shown += len(offered)
        if times:
            report[kind.value] = {
                **ratio(found, len(times)),
                "shown": round(shown / len(times), 1),
                "ms": round(sum(times) / len(times), 1),
            }
    return report


def print_islah(report: dict[str, Any]) -> None:
    print("== Islah (damaged lines of the Pritchett set) ==")
    for kind in RepairKind:
        value = report.get(kind.value)
        if value is None:
            print(f"  {kind.value:<8}nothing to test (no reviewed pairs)")
            continue
        print(f"  {kind.value:<8}poet's line offered {value['ok']}/{value['total']}"
              f" ({value['pct']:.1f}%), {value['shown']} shown, {value['ms']} ms")


def print_qafiya(report: dict[str, Any]) -> None:
    print("== Qafiya set (ghazals of Ghalib and Mir) ==")
    for label, key in (
        ("radif:", "radif"),
        ("qafiya word:", "qafiya_word"),
        ("vowel before the rawi:", "vowel"),
        ("accepted as faultless:", "accepted"),
        ("  legacy:", "legacy_accepted"),
    ):
        value = report[key]
        print(f"{label:<34}{value['ok']}/{value['total']} ({value['pct']:.1f}%)")
    print(f"{'ms/line:':<34}{report['ms_per_line']}")
    for miss in report["misses"]:
        print(f"  {miss['ghazal']}: {'; '.join(miss['faults']) or miss['radif']}")


def print_sourced(report: dict[str, Any]) -> None:
    def line(label: str, value: dict[str, Any]) -> None:
        print(f"{label:<34}{value['ok']}/{value['total']} ({value['pct']:.1f}%)")

    print("== Pritchett set (Ghalib and Mir) ==")
    line("line alone, dominant:", report["line_alone"])
    line("line alone, candidate:", report["line_candidate"])
    line("whole ghazal, dominant:", report["whole_ghazal"])
    print(f"{'line alone, misses:':<34}{report['no_meter']} without a meter,"
          f" {report['wrong_meter']} with another meter")
    for each in report["by_meter"]:
        print(f"  {each['ok']:>5}/{each['total']:<5} {each['pct']:5.1f}%  {each['meter']}")


def recorded_robustness() -> dict[str, Any]:
    return json.loads(ROBUSTNESS.read_text(encoding="utf-8")) if ROBUSTNESS.is_file() else {}


def print_robustness(report: dict[str, Any], before: dict[str, Any]) -> None:
    def figure(*path: str) -> str:
        """A share of ``report``, with the recorded one if that differs."""
        now, was = report, before
        for name in path:
            now, was = now[name], was.get(name, {})
        text = f"{now['ok']}/{now['total']} ({now['pct']:.1f}%)"
        same = not was or (was["ok"], was["total"]) == (now["ok"], now["total"])
        return text if same else f"{text}, was {was['pct']:.1f}%"

    print(f"== Robustness ({report['lines']} lines of the Pritchett set) ==")
    print("damage that breaks the meter:")
    for kind, found in report["damage"].items():
        print(f"  {kind + ':':<18}still accepted {figure('damage', kind, 'accepted')},"
              f" {found['accepted_by_unwritten_izafat']} by an unwritten izafat")
        print(f"  {'':<18}another meter alone {figure('damage', kind, 'another_meter_alone')}")
        print(f"  {'':<18}right word blamed {figure('damage', kind, 'blame_right')}")
        print(f"  {'':<18}and no sound word {figure('damage', kind, 'blame_only_right')}")
    print("same line in another spelling, meter kept:")
    for name in report["spelling"]:
        print(f"  {name + ':':<18}{figure('spelling', name)}")
    print("classical meters that fit a good line alone:")
    print(f"  {'one:':<18}{figure('ambiguity', 'one_meter')}")
    print(f"  {'several:':<18}{figure('ambiguity', 'several')}")


def print_rulings(report: dict[str, Any]) -> None:
    held = report["held"]
    print(f"== Rulings of the user ==\nlines read as ruled: {'':<13}"
          f"{held['ok']}/{held['total']} ({held['pct']:.1f}%)")


def print_v2(report: dict[str, Any], legacy: dict[str, Any]) -> None:
    def line(label: str, value: dict[str, Any], note: str = "") -> None:
        print(f"{label:<34}{value['ok']}/{value['total']} ({value['pct']:.1f}%){note}")

    def beside(key: str) -> str:
        return f"   legacy {legacy[key]['ok']}/{legacy[key]['total']}" if key in legacy else ""

    print("== ahang golden eval (engine: v2) ==")
    line("meter accuracy (dominant):", report["meter_accuracy_dominant"],
         beside("meter_accuracy_dominant"))
    line("meter accuracy (candidate):", report["meter_accuracy_candidate"],
         beside("meter_accuracy_candidate"))
    if "foot_alignment" in legacy:
        fa = legacy["foot_alignment"]
        note = f"   legacy {fa['positions_ok']}/{fa['positions_total']}"
        line("foot alignment:", report["foot_alignment"], note)
    for miss in report["misses"]:
        print(f"  miss {miss['key']}: expected {'/'.join(miss['expected'])}, got {miss['got']};"
              f" candidates {', '.join(miss['nearest']) or 'none'}")
    corpus = report["corpus"]
    if corpus["lines"]:
        line("corpus lines matched:", corpus["v2_matched"],
             f"   legacy {corpus['legacy_matched']['ok']}")
        print("of the lines legacy matched:")
        line("  v2 matches too:", corpus["matched_by_both"])
        line("  same dominant meter:", corpus["same_dominant"])
        line("  legacy meter among top-K:", corpus["legacy_among_exact"])
    for label, ms in (("v2", report["ms_per_line"]), ("legacy", legacy.get("ms_per_line"))):
        if ms:
            print(f"{'ms/line (' + label + '):':<34}"
                  f"mean {ms['mean']} | median {ms['median']} | p95 {ms['p95']}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Evaluate the v2 golden set.")
    ap.add_argument("--json", action="store_true", help="machine-readable output")
    ap.add_argument(
        "--fail-under",
        type=float,
        default=0.0,
        help="exit 1 if dominant meter accuracy is below this (0..1)",
    )
    ap.add_argument("--engine", choices=("legacy", "v2"), default="legacy")
    ap.add_argument(
        "--no-corpus", action="store_true", help="v2 only: verified lines alone"
    )
    ap.add_argument(
        "--record", action="store_true", help="v2 only: make the robustness figures the new record"
    )
    args = ap.parse_args()
    if args.record and (args.engine != "v2" or args.no_corpus):
        ap.error("--record needs --engine v2 and the whole evaluation")

    verified = load_jsonl(VERIFIED)
    entries = [e for e in verified if e.get("status") == "verified"]
    pending = len(verified) - len(entries)
    baseline_rows = load_jsonl(BASELINE)
    baseline = {str(r["key"]): r for r in baseline_rows if "key" in r}

    if args.engine == "v2":
        corpus = [] if args.no_corpus else baseline_rows
        v2 = evaluate_v2(V2Engine(), entries, corpus)
        sourced = PRITCHETT.is_file() and not args.no_corpus
        if sourced:
            services = build_services(PROJECT_ROOT / "data")
            v2["pritchett"] = evaluate_sourced(services, PRITCHETT)
            v2["qafiya"] = evaluate_qafiya(services)
            v2["islah"] = evaluate_islah(services, PRITCHETT)
            v2["rulings"] = evaluate_rulings(services, load_rulings(RULINGS))
            stack = build_stack(PROJECT_ROOT / "data")
            v2["robustness"] = evaluate_robustness(services, stack, PRITCHETT)
        if args.json:
            print(json.dumps(v2, ensure_ascii=False, indent=2))
        else:
            print_v2(v2, evaluate(baseline, entries) if baseline else {})
            if sourced:
                print_sourced(v2["pritchett"])
                print_qafiya(v2["qafiya"])
                print_islah(v2["islah"])
                print_rulings(v2["rulings"])
                print_robustness(v2["robustness"], recorded_robustness())
        if args.record:
            figures = json.dumps(v2["robustness"], indent=2)
            ROBUSTNESS.write_text(f"{figures}\n", encoding="utf-8")
        if entries and v2["meter_accuracy_dominant"]["pct"] / 100.0 < args.fail_under:
            raise SystemExit(1)
        return

    if not baseline:
        msg = "baseline.jsonl missing/empty — run scripts/export_legacy_baseline.py first"
        if args.json:
            print(json.dumps({"error": msg}, ensure_ascii=False))
        else:
            print(f"== ahang golden eval ==\n{msg}")
        raise SystemExit(1 if entries else 0)

    report = evaluate(baseline, entries)
    report["pending_candidates"] = pending

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("== ahang golden eval ==")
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
