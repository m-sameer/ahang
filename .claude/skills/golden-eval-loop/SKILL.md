---
name: golden-eval-loop
description: The golden evaluation loop for ahang — exporting the legacy baseline, hand-auditing tests/golden/verified.jsonl, running scripts/eval_golden.py, and interpreting meter-accuracy / foot-alignment / ms-per-line regressions. Use when implementing or changing scansion behavior, when a milestone is about to be declared done, or when the user asks about baseline/golden metrics.
---

# Golden evaluation loop

The truth for "correctness" is `tests/golden/pritchett.jsonl` (the golden
dataset, locked) and `tests/golden/verified.jsonl` (hand-audited). The legacy
baseline is only a regression signal.

## The loop

```sh
# 1. Export (or refresh) the legacy baseline. ~180 ms/line cold;
#    18,218 lines ≈ 55 min. Run in the background; --resume to continue.
#    After a change of the corpus, --reuse scans only the new texts.
uv run python scripts/export_legacy_baseline.py --resume

# 2. Evaluate against the hand-audited golden set.
uv run python scripts/eval_golden.py
uv run python scripts/eval_golden.py --json      # machine-readable
uv run python scripts/eval_golden.py --fail-under 0.9

# 3. Evaluate the v2 engine (scans live, ~20 s; --no-corpus for verified only).
uv run python scripts/eval_golden.py --engine v2

# 4. Around every change of the engine: what else did it touch?
uv run python scripts/corpus_diff.py save .snapshots/before.jsonl      # before
uv run python scripts/corpus_diff.py compare .snapshots/before.jsonl   # after
```

`--engine v2` also reports the user's rulings and the robustness figures (broken
lines that pass, blame, spellings) beside the record in `robustness.json`.

## Files & invariants

* `tests/golden/baseline.jsonl` — **machine-generated** by
  `scripts/export_legacy_baseline.py`; never hand-edit. One object per
  misra: `key`, `raw`, `cleaned`, `candidates[]` (meter_name, meter_id,
  meter_roman, feet, meter_pattern, full_code, word codes, is_default),
  `dominant`, `ms`.
* `tests/golden/verified.jsonl` — hand-audited truth. Entry schema:
  `key`, `raw`, `expected_meter`, `expected_meter_id` (nullable),
  `expected_feet` (optional), `status` (`candidate` → `verified`), `note`.
  Only `verified` entries count toward accuracy; `candidate` entries are
  reported separately as pending.
* `tests/golden/pritchett.jsonl` — **locked**; same schema, `status` is
  `sourced`. The meter is Pritchett's; the Urdu spelling, and which form of a
  meter a line uses, were derived by a script (see each `note`). Scored with
  `--engine v2`, by line and by whole ghazal.
* `key` formats: `corpus|<corpus_id>|<xml_id>|<line_n>` (corpus rows) and
  `golden|<idx>` (golden-set rows, scanned from verified.jsonl itself).

## Metrics (eval_golden.py)

* **meter accuracy (dominant)** — verified lines where the baseline
  dominant meter equals `expected_meter` (by name, or by
  `expected_meter_id` when given).
* **meter accuracy (candidate)** — verified lines where the expected
  meter appears anywhere in `candidates[]` (structural match exists,
  ranking/preference was wrong).
* **foot alignment** — for entries with `expected_feet`, the fraction of
  foot positions where the dominant candidate's feet agree position-wise.
* **ms/line** — mean / median / p95 of the baseline `ms` field
  (cold-engine, per-line fresh instance; treat as a relative signal).

With `--engine v2`, meters are compared by **slug**: v2 unifies meters that
legacy listed under several names. The corpus figures measure agreement with
legacy, not correctness.

## Rules of thumb

* dominant-accuracy high but candidate-accuracy higher → the matcher finds
  the right meter but the **scoring/tie-break** picks the wrong one
  (check `ScoringConfig.meter_priors`, `attested_bonus`, usage ordering).
* candidate-accuracy also low → the **word scanner or normalizer** is
  producing the wrong code (check `full_code` vs the expected feet in the
  baseline row; the word codes localize the fault).
* foot-alignment low with meter-accuracy high → feet **segmentation /
  foot_breaks** are wrong (legacy duplicate-name ambiguity — prefer
  `expected_meter_id` in the golden entry).
* A regression on `verified` entries is a **release blocker**; a change on
  `candidate` entries is informational until the user audits them.
* Never tune the engine to make `candidate` entries pass before the user
  has audited them — that is how word/sher-specific hacks get back in
  (AGENTS.md invariant 2 forbids them).

## Extending the golden set

Add a `golden|<idx>` entry to `verified.jsonl` (next free idx), re-run the
exporter with `--resume` (it scans verified.jsonl rows too), re-evaluate.
Corpus-derived entries use `corpus|...` keys and need no re-export.
