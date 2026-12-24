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

What the engine calls each letter (`src/aruuz/rhyme/profile.py`):

* **ridf** — the long vowel right before the rawi (کار, نور, تحریر).
* **ridf-e-zaid** — a sakin consonant between ridf and rawi (دوست).
* **qaid** — a sakin consonant before the rawi without a ridf (درد, صبر).
* **tasis**, **dakhil** — an alif, one moving consonant, then the rawi
  (کامل: ا, م).
* **vasl** and what follows — the letters of an ending after the rawi.

## 2. Kinds of qafiya

Defined by the rawi's vowel (user ruling 2026-12-23), not by the radif:

* **muqayyad (مقید)** — the rawi is sakin (carries no vowel).
* **mutlaq (مطلق)** — the rawi is mutaharrik (carries a vowel).

## 3. Uyūb-e-qafiya (inter-couplet faults)

A fault is **not** a letter slot — it is a divergence *between
couplets* in a letter that should be invariant across the poem's
qafiya. The v2 contract models them as `QafiyaFaultKind`:

* `ITA` — the matla rhymes only by repeating a suffix (درد مند / حاجت مند).
  The hidden kind (دانا / بینا) is not detected.
* `SHAYGAN` — ita with a plural ending (یاراں / رنداں, مردان / زنان). A word
  whose ان belongs to the root (میدان, زندان) is no plural; plurals that the
  dictionary does not mark are listed in `data/qafiya.yaml`.
* `SINAD` — the ridf or the qaid differs (نار / نور, صبر / قہر), or the vowel
  before it (hazw: جَست / جُست).
* `IQWA` — the vowel *on* a mutlaq rawi differs (majra). It shows only where the
  text writes that vowel.
* `IKFA` — the rawi itself differs (کتاب / آپ).
* `GHULU` — the rawi is sakin in one line and mutaharrik in another.

**Tawjih** — the vowel before a muqayyad rawi. If only that differs (پر / کافر),
the qafiya is valid and `diagnostics` says `sinad-e-tawjih: پر / کافر` (user
ruling 2026-12-23). Before a mutlaq rawi it is free. A word with several
pronunciations (دَہْر, دَہَر) rhymes with any of them; never add one to the
dictionary to silence a fault.

Taʿaddi is left out (user ruling 2026-12-23). Not faults but notes
(`QafiyaNoteKind`): letters of one sound (س / ص), qafiya-e-mamula, a repeated
qafiya, a missing radif, a vowel the dictionary does not have.

Each `QafiyaFault` records the two affected misras (0-based) and a
detail string.

## 4. Pipeline (Phase 4)

1. Take `NormalizedLine` tokens (the *same* normalizer as scansion) —
   one `NormalizedLine` per misra.
2. Choose which lines rhyme (`scheme.py`): ghazal, masnavi or rubai.
3. Find the radif: the longest shared ending, unless a shorter one rhymes
   better. It may begin inside a word (mamula).
4. The word before the radif is the qafiya; find the rawi, taking off endings
   that are declared in `data/qafiya.yaml`, and compare every line with the
   rhyme most lines share.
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

v2 accepts the pairs in `data/qafiya.yaml` (`same_sound`) and adds a note. ن and ں are not such a pair: they are two
sounds (user ruling 2026-12-24). A future lenient mode may add more (e.g. ق↔ک, ع↔غ) — that is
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
