# Qafiya (rhyme) rules — project reference

## 1. Anatomy: the 9 huruf-e-qafiya + radif

The qafiya is analyzed in **letters** (huruf-e-qafiya), not whole words.
The anchor is the **harf-e-rawi** (the rawi is a *letter*, not a word).
The letter slots, in word order (head → tail), grouped relative to the
rawi:

| group | slots (word order) | role |
|---|---|---|
| pre-rawi | tasis → dakhil → ridf → ridf-e-zaid → qaid | the letters between the head of the word and the rawi |
| core | **rawi** (harf-e-rawi) | the single anchor letter of the qafiya |
| post-rawi | vasl → khuruj → mazid → nairah | the letters between the rawi and the tail of the word |
| refrain | radif | the constant refrain following the qafiya word (may be empty) |

* **rawi (رو)** — the harf-e-rawi: the one letter every qafiya of the
  poem must share. It is a single letter.
* **radif (رادیف)** — the identical refrain following every qafiya word
  (e.g. `-hū`, `-ān`); it is *not* part of the qafiya.
* The remaining seven slots (`tasis`, `dakhil`, `ridf`, `ridf_e_zaid`,
  `qaid`, `vasl`, `khuruj`, `mazid`, `nairah`) are the letter positions
  relative to the rawi. A slot may be empty when the qafiya word is too
  short to carry it.

> **Status of the per-letter definitions**: the *structure* (9 letters +
> radif, rawi = harf-e-rawi, pre/core/post grouping) is locked in the
> v2 contract (`QafiyaAnatomy`). The one-line role gloss of each letter
> follows the classical manuals and is finalized in Phase 4 alongside
> the corpus — do not invent letter-by-letter rules before then.

## 2. Kinds of qafiya

Defined by the rawi's vowel (user ruling 2026-12-23), not by the radif:

* **muqayyad (مقید)** — the rawi is sakin (carries no vowel).
* **mutlaq (مطلق)** — the rawi is mutaharrik (carries a vowel).

The docstring of `KafiyaKind` in the locked `core/models.py` still describes
the radif; it is to be corrected, with a lock-table row, before Phase 4.

## 3. Uyūb-e-qafiya (inter-couplet faults)

A fault is **not** a letter slot — it is a divergence *between
couplets* in a letter that should be invariant across the poem's
qafiya. The v2 contract models them as `QafiyaFaultKind`:

* `ITA` — the ita position differs between two qafiya.
* `SINAD` — the sinad position differs between two qafiya.
* `IQWA` — an iqwa fault (a letter dropped/shifted in one qafiya).
* `IKFA` — an ikfa fault (a letter stopped where another is open).
* `SHAYGAN` — a shaygan fault (an extra/foreign letter in one qafiya).

Each `QafiyaFault` records the two affected misras (0-based) and a
detail string.

## 4. Pipeline (Phase 4)

1. Take `NormalizedLine` tokens (the *same* normalizer as scansion) —
   one `NormalizedLine` per misra.
2. Strip the radif (the maximal identical suffix across all lines of the
   poem, excluding the matla).
3. Take the final token of each line = the qafiya word; extract the
   harf-e-rawi and the surrounding letter slots.
4. Verify the shared letter structure across all qafiya; collect
   per-slot divergences as `QafiyaFault`s.
5. Emit `KafiyaResult`: `qafiyas` (the qafiya words), `kind`
   (muqayyad/mutlaq), `anatomy`, `is_valid`, `faults`, diagnostics.

## 5. Phonetic equivalences (script-level, strict mode)

The legacy kafiya check maps these letters before comparison:

| letter | maps to |
|---|---|
| ث | س |
| ص | س |
| ذ | ز |
| ض | ز |
| ظ | ز |
| ح | ہ |
| ط | ت |

These are *phonetic* (same articulation) and are allowed in the strict
legacy MVP. A future lenient mode may add more (e.g. ق↔ک, ع↔غ) — that is
a policy decision (ScoringConfig-era knobs), not a model change.

## 6. Legacy caveats

* Legacy radeef positions follow the ghazal convention (matla: line 1;
  later couplets: line 2), computed over non-empty lines.
* The legacy single-token stoplist is empty (`{}`) — trivial qafiya
  words are not filtered. Keep a policy knob for that in Phase 4.
* The legacy MVP compares whole-word (phonetic) suffixes rather than
  letter slots; the v2 letter-slot model supersedes it. Parity on the
  legacy behavior is tracked through the golden set, not by copying the
  whole-word comparison.
* `kafiya_index.pkl` is pickled and read-only-legacy; v2 replaces it with
  the indexed SQLite kafiya tables in `data/aruuz_nigar.db`, and
  `Lexicon.query_by_weights` provides the reverse vazn search for
  candidate qafiya words.
