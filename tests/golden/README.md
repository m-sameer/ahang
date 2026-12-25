# Golden set — audit instructions

## Files

* `baseline.jsonl` — machine-generated legacy-engine output
  (`scripts/export_legacy_baseline.py`). One JSON object per misra with
  `key`, `raw`, `cleaned`, `candidates[]` (meter_name, meter_id, feet,
  meter_pattern, full_code, word codes, is_default), `dominant`, `ms`.
  **Never hand-edit.**
* `verified.jsonl` — hand-audited truth. One JSON object per entry:

```json
{
  "key": "golden|0",
  "raw": "دم اندھیرے میں گھٹ رہا ہے خمارؔ",
  "expected_meter": "خفیف مسدس مخبون محذوف",
  "expected_meter_id": null,
  "expected_feet": "",
  "status": "candidate",
  "note": ""
}
```

  * `key` — join key into `baseline.jsonl` (`corpus|<corpus_id>|<xml_id>|<line_n>`
    or `golden|<idx>`).
  * `expected_meter` — the bahr name as a master of the art would name it.
    With duplicated legacy names, this is the *disambiguated* choice: prefer
    `expected_meter_id` (the legacy index) when you know it.
  * `expected_feet` — optional; space-separated arkan (legacy Urdu names,
    e.g. `مفعولن مفعولن ...`) used for the foot-alignment metric.
  * `status` — `candidate` (seeded, unreviewed) → `verified` (audited
    against the raw text). `legacy_quirk` = entry kept for parity
    tracking but outside the classical-meter contract (counted as
    pending, never as accuracy).

* `pritchett.jsonl` — **the golden dataset, locked** (never edit or
  regenerate without the user's sign-off). 10,498 lines of Ghalib and Mir,
  same schema, `status: sourced`, `key` = `poet|ghazal.verse.line`. The meter
  is the one Frances Pritchett gives the ghazal. The Urdu spelling was
  generated from her transliteration, and where a meter has several forms the
  form was chosen by scansion; `note` says so.

* `pritchett_corruptions.yaml` — lines of the Pritchett set whose text is wrong,
  with the right text (approved by the user). They are scanned and counted as they
  stand; the site shows the correction beside them.
* `qafiya.jsonl` — **locked** like the Pritchett set; test set for the rhyme engine, built by
  `scripts/build_qafiya_set.py`: the rhyming lines of 510 ghazals of Ghalib and
  Mir, with `radif`, `qafiyas` and `vowels` (the short vowel before the last
  letter, "" if it is long or unclear) read off Pritchett's transliteration.
  Ghazals where transliteration and Urdu text disagree on the radif, or with
  fewer than three rhyming lines, are left out.
* `qafiya_baseline.jsonl` — whether legacy accepts each of those ghazals
  (`scripts/export_legacy_qafiya.py`).

* `rulings.jsonl` — the user's rulings on lines that had no meter: `text`, `meter`
  (slug), `words` with the weights ruled for them, `ruling` (`engine`: the verse is
  right; `text`: the text was wrong and is given as corrected). `failing: true` means
  the engine does not read the line so yet. The meter is that of the line's poem;
  only `bd-dibacha-c1-l1`, which stands outside any poem, had its meter read off the
  line itself. Lines still in question are left out; see `docs/reviews/`.
* `robustness.json` — recorded figures of `scripts/robustness.py`.

`baseline.jsonl` covers nusakh 1.1.1. It was made with commit ef496b0 of aruuz-nigar and
its dictionary of 2026-12-23; the checkout has changed since, and gives other results.

## Workflow

1. Open `verified.jsonl`. For each `candidate`: read the sher aloud,
   determine the bahr (and, for foot alignment, the arkan sequence).
   Compare with the legacy `dominant` in `baseline.jsonl` (same `key`).
2. If the legacy dominant is wrong, keep your `expected_meter` as the
   disambiguated truth — the point of the golden set is to catch exactly
   these cases (duplicate names, preference-tie errors).
3. Set `"status": "verified"`. Add `note` when a legacy candidate is close
   but wrong (useful for Phase 2 regression triage).
4. Run `uv run python scripts/eval_golden.py` — only `verified` entries
   count toward accuracy.
