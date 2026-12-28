# AGENTS.md — ahang (always-on rules)

## Project identity

Clean-sheet, production-grade Python 3.12+ hexagonal library + local server
for classical Perso-Urdu prosody (**ilm-e-aruz**) and rhyme
(**ilm-e-qafiya**). The legacy engine at `../aruuz-nigar` is a **read-only
behavioral oracle** — never modify it. Its behavior is frozen in
`docs/LEGACY_SPEC.md`. A secondary oracle is the C# / C reference at
`../Aruuz-Core`.

## Phase plan

| Phase | Scope | Status |
|---|---|---|
| 1 | Audit, `LEGACY_SPEC.md`, scaffold, core contracts (`models.py`, `protocols.py`, `ScoringConfig`), baseline exporter, golden eval loop | **done — contract signed off 2026-12-23** |
| 2 | `data/` YAML (arkan-e-asli, usul, zihafat, buhur, licenses) → deterministic trie/WFST compilation at startup; read-only SQLite lexicon (`aruuz_nigar.db`, replaces `kafiya_index.pkl`); `aruuz/scansion` engine; parity vs baseline | **done — signed off 2026-12-23** |
| 3 | `aruuz/adapters`: thin FastAPI + Jinja2/HTMX web, Typer CLI | **done — signed off 2026-12-23** |
| 4 | `aruuz/rhyme` engine on the same `NormalizedLine` tokens + phonology; FastMCP server (stdio, or HTTP on 127.0.0.1; in-process) | **done — signed off 2026-12-23** |
| 5 | `aruuz/islah`: where a line leaves its meter, and the page sets its weights over the meter's, line by line and as it is typed, without suggestions (user, 2026-12-24); the CLI, API and MCP tool also offer small repairs, never moved words | **done — signed off 2026-12-24** |

## Architecture (hexagonal)

```
src/aruuz/
  core/        PURE & STATELESS. Frozen models, Protocols, ScoringConfig.
               ZERO imports of fastapi / fastmcp / typer / jinja2 /
               sqlite3 / yaml / socket / os.path-I/O.  (enforced in tests)
  scansion/    (Phase 2) meter registry + matcher; consumes core ports
  rhyme/       (Phase 4) MUST consume the same NormalizedLine tokens +
               phonology as scansion
  islah/       (Phase 5) repairs, tried with the scansion matcher
  adapters/    (Phase 3/4) thin shells: FastAPI+Jinja2/HTMX, FastMCP
               (stdio, HTTP) in-process, Typer CLI.  No business logic.
data/          declarative YAML (usul, arkan-e-asli, zihafat, buhur)
               + read-only SQLite aruuz_nigar.db
```

## Invariants (non-negotiable)

1. **Span fidelity** — `normalize` preserves exact `CharSpan`s back to the
   raw RTL input. Every downstream artifact must be traceable to raw text.
2. **One place for tuning** — ALL scoring weights/penalties live in
   `ScoringConfig`. No word/sher-specific hacks in the matcher (the legacy
   had them — see LEGACY_SPEC §13; they stay in the spec, not in v2 code).
3. **Explainability** — every `ScanResult` exposes meter lineage (zihaf
   provenance), licenses used (with spans), top-K alternatives, and exact
   divergence localization.
4. **Purity** — core is frozen dataclasses + protocols; no mutable state,
   no I/O, no singletons with side effects.
5. **Deterministic compilation** — meters compile from `data/*.yaml` to a
   deterministic trie/WFST at startup. `1`/`2` weights are *only* the
   compiled runtime representation; the YAML speaks classical terms.

## Who signs off

Until 2026-12-28 this was Mohammad Sameer. From that date it is the new maintainer,
`amrht` on GitHub, by Mohammad Sameer's decision. Where a rule here, in the skills,
scripts or tests asks for the user's sign-off, approval or ruling, it means the
maintainer's. Earlier approvals and rulings stand as they are recorded, under the name
they were given in.

## Contract lock

`src/aruuz/core/models.py` and `src/aruuz/core/protocols.py` are **LOCKED**
as of 2026-12-23 (Phase 1). Any change requires:

1. a row in the lock history table below,
2. a note in `docs/LEGACY_SPEC.md` if it affects the legacy cross-reference,
3. explicit user sign-off before the change is made.

`tests/golden/pritchett.jsonl` and `tests/golden/qafiya.jsonl` are locked the
same way. A change to either needs
the user's sign-off, a row below and the new checksum in
`tests/test_eval_golden.py`.

| Date | Change | Approved by |
|---|---|---|
| 2026-12-23 | Initial lock: models.py, protocols.py, ScoringConfig | Mohammad Sameer — 2026-12-23 |
| 2026-12-23 | Phase 1 audit fixes (per user feedback): qafiya anatomy = the 9 huruf-e-qafiya + radif, rawi = harf-e-rawi (a letter, not a word); `ita`/`sinad` moved out of anatomy into `QafiyaFaultKind`/`QafiyaFault` on `KafiyaResult.faults`; `KafiyaKind` → MUQAYYAD/MUTLAQ; `KafiyaResult.rawis` → `qafiyas`. `MeterCandidate.licenses` per-candidate (`ScanResult.licenses` now a property). `LicenseKind`: `ARAF_ATAF` → `WAW_E_ATF`, + `ISHBA`, `TASHDID`. `WordReading.alternatives` validated. `Meter.legacy_id` optional + `mora_equivalence` hook. `ScoringConfig.meter_priors` empty by default, slug-keyed (C-8). Protocols: `by_legacy_id` → `tuple[Meter, ...]`, `KafiyaMatcher.analyze(Sequence[NormalizedLine])`, `Lexicon.query_by_weights`, `ScansionEngine.scan_lines`. | Mohammad Sameer — 2026-12-23 |
| 2026-12-23 | `KafiyaKind` docstring: muqayyad / mutlaq defined by the rawi's vowel (sakin / mutaharrik), not by the radif. Description only; members and values unchanged. | Mohammad Sameer — 2026-12-23 |
| 2026-12-23 | `MeterCandidate.word_weights` added (default `()`): the weights each word has in that candidate, so adapters can show them without prosody logic. No legacy cross-reference affected. | Mohammad Sameer — 2026-12-23 |
| 2026-12-23 | Phase 4 qafiya: `QafiyaFaultKind` + `GHULU`, and every fault described as in the manuals; new `QafiyaNoteKind`, `QafiyaNote`, `QafiyaWord` (spans, vowel); `KafiyaResult` + `words`, `notes`, and `kind` / `anatomy` may be `None` (no qafiya); `KafiyaMatcher`: the qafiya is the word before the radif, not the final token. No legacy cross-reference affected. | Mohammad Sameer — 2026-12-23 |
| 2026-12-23 | `tests/golden/pritchett.jsonl` added as the golden dataset and locked (SHA-256 `b4aa1d98…`). | Mohammad Sameer — 2026-12-23 |
| 2026-12-23 | `tests/golden/qafiya.jsonl` (510 ghazals) locked (SHA-256 `5750c219…`). | Mohammad Sameer — 2026-12-23 |
| 2026-12-23 | `QafiyaFaultKind` docstring: iqwa is the vowel on a mutaharrik rawi; another vowel before the ridf or qaid is sinad. Description only; members and values unchanged. No legacy cross-reference affected. | Mohammad Sameer — 2026-12-23 |
| 2026-12-24 | The project is renamed ahang: first docstring line of `models.py` and `protocols.py`. Description only. | Mohammad Sameer — 2026-12-24 |
| 2026-12-24 | `ScoringConfig.poem_regular_share` added (default 0.75): the share of a poem's lines a classical meter must fit to lead it over a free-count one. No legacy cross-reference affected. | Mohammad Sameer — 2026-12-24 |
| 2026-12-25 | `ReadingSource` + `OLD_SPELLING`, `IZAFAT_FORM`, `HALF_SPACE`, `MARKS`: why a word was read as it was. Existing values unchanged; no line scans differently. No legacy cross-reference affected. | Mohammad Sameer — 2026-12-25 |
| 2026-12-25 | `ScanResult.rivals` (default `()`) and `ScanResult.is_ambiguous`: the other classical meters a line fits as well as its dominant one. No line scans differently. No legacy cross-reference affected. | Mohammad Sameer — 2026-12-25 |
| 2026-12-25 | `Break`, `MeterCandidate.breaks` (default `()`): every place where one change would mend a line. `ScanResult.departure` (default `None`): where a line in another meter leaves its poem's. No line scans differently. LEGACY_SPEC C-42. | Mohammad Sameer — 2026-12-25 |

## Terminology

Classical terminology is the source of truth:

* 8 arkan-e-asli; usul built from sabab/watad
* zihafat/ʿilal: taskin-e-awsat, rubāʿī akhram/akhrab, bahr-e-hindi,
  bahr-e-zamzama, and the standard ʿilal (ḥadaf, rafʿ, kasf, ...)
* licenses (rukhṣat / zarurat-e-sheri): isqat-e-harf, he-e-mukhtafi,
  waw-e-ma'dula, waw-e-atf, izafat, nun-e-ghunna, ishbā, tashdīd (+
  legacy operational rules: al-prefix, word grafting, final-vowel
  weakening, nasal-coda split)
* qafiya: the 9 huruf-e-qafiya — pre-rawi (tasis, dakhil, ridf,
  ridf-e-zaid, qaid), the core **rawi = harf-e-rawi (a letter, not a
  word)**, post-rawi (vasl, khuruj, mazid, nairah) — plus radif.
  Uyūb-e-qafiya (inter-couplet faults): ita, sinad, iqwa, ikfa, shaygan,
  ghulu.
  Kinds: muqayyad / mutlaq.

## Record of work

`docs/CHANGELOG.md` says what each piece of work changed, what was tried and left out,
and the figures before and after. Add to it with every change of the engine or site.

## Golden evaluation loop

* `tests/golden/baseline.jsonl` — **machine-generated** by
  `scripts/export_legacy_baseline.py`. Never hand-edit.
* `tests/golden/verified.jsonl` — **hand-audited by the user**. The only
  hand-checked truth. Entries are `candidate` until the user flips them
  to `verified`.
* `tests/golden/pritchett.jsonl` — **the golden dataset, LOCKED** (user,
  2026-12-23): 10,498 lines of Ghalib and Mir with the meter Frances
  Pritchett gives each ghazal. Never edit or regenerate it without the
  user's say-so; the edit hook blocks it and a test pins its SHA-256.
  Lines whose text is wrong are listed with the right text in
  `pritchett_corruptions.yaml`; they are still scanned and counted as they stand.
* `tests/golden/qafiya.jsonl` — **LOCKED** (user, 2026-12-23): radif, qafiya word and vowel of 510 ghazals,
  **machine-generated** by `scripts/build_qafiya_set.py` from the
  transliteration in `pritchett.jsonl`; `qafiya_baseline.jsonl` is the
  legacy verdict on them (`scripts/export_legacy_qafiya.py`). Never hand-edit.
* `tests/golden/rulings.jsonl` — 113 lines the user ruled on (2026-12-25), with the
  weights of the ruled words. All hold (2026-12-25). `failing` marks one not read as
  ruled; take it off when a change mends the line. The answers themselves are in `docs/reviews/`.
* `tests/golden/robustness.json` — how many deliberately broken lines still pass, how
  often the right word is blamed, and what other spellings cost
  (`scripts/robustness.py`). A test refuses a change that lets more broken lines
  pass. Write a new record (`--engine v2 --record`) only for a change the user agreed to.
* `scripts/corpus_diff.py` — every line whose reading a change alters. `save` before
  an engine change, `compare` after it, and look at what it touched.
* `scripts/infer_weights.py` — weights of unknown words, inferred from the meter of
  their lines; `--check` tests it on known ones. Never feed it the Pritchett set to
  propose words: the engine is measured on that.
* `scripts/eval_golden.py` — reports meter accuracy (dominant + candidate),
  foot alignment, and ms/line (mean/median/p95).

## Robustness roadmap (approved by the user, 2026-12-25)

1. Measurement: rulings, broken lines, spellings, corpus diff. **Done, committed 2026-12-25.**
2. Normalization, and written marks as constraints: one codepoint for each letter,
   half-spaces as compound boundaries, marks that rule readings out. **Done, signed off
   2026-12-25.**
3. Lexicon and word formation: the rulings in `docs/reviews/` (all 97 hold), old
   spellings. **Done, signed off 2026-12-25.** Each kind of fallback has its
   own `ReadingSource`. Affix rules were measured
   and left out then; since 2026-12-26 those that beat the spelling rules are in
   `indic.yaml` and `persian.yaml` (C-49).
4. Costs and ranking. A line alone now takes the canonical meter as a poem does.
   **Done, signed off 2026-12-25.** Measured and left out: license penalties (they do not
   help), and two unwritten izafats in a line (2 lines gained, 4 more broken ones pass).
   An ambiguous line names its `rivals`.
5. Blame and traces. A line that fits no meter is held against its poem's own, and
   breaks at the fewest neighbouring words that must change (`scansion/breaks.py`).
   `breaks` lists every such place, `departure` shows a line that strays into another
   meter. **Done, signed off 2026-12-25.**

Loosen nothing to win lines: each step shows its corpus diff and the robustness figures.

## Open work

* The word pairs in `data/islah.yaml` are all `proposed`; the CLI, API
  and MCP tool offer no other form of a word until the user approves some.
* Text without izafat marks. Iqbal's Urdu books as typed on allamaiqbal.com
  (9,557 lines, nearly no izafat written) keep to their poem's meter in 79.2% of
  lines, against 95.8% for the marked `nusakh` 1.1.1 text (measured 2026-12-25; not a
  tracked benchmark). The engine supplies one unwritten izafat per line, and none
  after ہ or a vowel, nor on words of two letters; two per line is the next step.
* `NearestMeters` lets a weakened vowel pass for the extra short a line may end in,
  which the matcher forbids, so a line such as «قاتل اگر رقیب ہے تو تم گواہ ہو ہو» is
  given a meter with no divergence. Islah applies the rule (`drafting`). In ordinary
  taqti it would take the meter from 43 `nusakh` lines and mend 3 of Pritchett's in
  their ghazal (one line loses its candidate).
  Ruled out by the user, 2026-12-24: ordinary taqti stays as it is.
* Qafiya: hidden ita, and ita where a compound is written as two words
  (درد مند), are not reported.
* Four poems of Ghalib in the `nusakh` text print a ن among ں rhymes (شبستان
  among گریباں) and so are reported as ikfa; likely misprints, not yet confirmed.

* The guide on the home page explains شتر گربہ and تقابلِ ردیفین; no engine looks for
  them.

## Bugs

The user lists bugs in `docs/bugs.yaml`. On "fix the open bugs": reproduce each,
group those with one cause, write a failing test, fix, then mark it `fixed` with
the test's name. Where the prosody is unclear, mark it `question` and ask.

## Package

`src/ahang` is the public way in; `aruuz` holds the parts. A new file in `data/` that the
engine reads goes into `force-include` in `pyproject.toml`. Addresses outside the site
stand only in `web/links.py`. Publishing is in `docs/DEPLOY.md`.

A push to `main` deploys the site (`.github/workflows/deploy.yml`), so push there only
what the user agreed to put live.

## Tooling gates (every milestone must pass)

```sh
uv run ruff check .
uv run pyright
uv run pytest
uv run python scripts/eval_golden.py   # once the baseline exists
```

## Never do this

* Copy legacy architecture: no mutable `Lines`/`Words` state machines, no
  pickled indices, no auto-discovered Flask routes.
* Add runtime dependencies to `src/aruuz/core/` (no yaml/sqlite/network).
* Modify anything under `../aruuz-nigar` or `../Aruuz-Core`.
* Bump or remove the contract lock without sign-off.
