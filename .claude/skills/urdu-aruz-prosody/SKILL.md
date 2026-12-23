---
name: urdu-aruz-prosody
description: Domain knowledge for classical Perso-Urdu prosody (ilm-e-aruz) and rhyme (ilm-e-qafiya) in this project. Use when implementing or debugging scansion, meter matching, zihafat derivation, license (rukhṣa) handling, or kafiya/qafiya analysis, when reading or writing data/*.yaml meter declarations, or when auditing results against classical meter names.
---

# Urdu Aruz Prosody (project domain skill)

Canonical reference for the classical terminology this project uses. The
legacy behavior spec is `docs/LEGACY_SPEC.md`; the generated meter inventory
is `references/zihafat_table.md`; qafiya rules are `references/qafiya_rules.md`.

## Core vocabulary

* **Bahr (بحر)** — a meter family. The legacy inventory uses 20: hazaj,
  rajaz, ramal, mutaqārib, mutadārik, kāmil, wāfir, muḍāriʿ, mujtathth,
  munsariḥ, muqtaḍab, sarīʿ, khafīf, ṭawīl, madīd, basīṭ, qarīb, jadīd,
  mushākil, jamīl.
* **Rukn (رکن), pl. arkān / arkan-e-asli** — the feet. 8 original feet;
  32 in the legacy table (the rest derived via zihafat). See
  `references/zihafat_table.md` §3.
* **Usul (أصول)** — the foot sequence of a bahr variant, classified by
  feet per sher (murabbaʿ 4 / musaddas 6 / musamman 8). Feet are built
  from sabab (two-letter) and watad (three-letter) units.
* **Shatr (شطر)** — hemistich. In legacy patterns the `+` marks the shatr
  break (9 of the 130 regular meters).
* **Zihafat / ʿilal (زحافات وعلل)** — licensed modifications of a base
  meter: maḥdhūf, makhbūn, maṭwī, maqbūḍ, makfūf, mashkūl, maksūf,
  maqṭūʿ, akhram, akhrab, ashtar, abtar, plus taskīn-e-awsat. Use the
  definitions (with worked feet) in
  `references/zihafat_table.md` §2.
* **Licenses (ruḥa)** — word-level accommodations: isqat-e-harf
  (elision of a letter), he-e-mukhtafi (hidden he), waw-e-ma'dula
  (elided waw), izafat, nun-e-ghunna; plus legacy operational rules
  (al-prefix absorption, ataf و, word grafting / وصال الف,
  final-vowel weakening, nasal-coda split).
* **Qafiya (قافیہ)** — rhyme. Anatomy: the 9 huruf-e-qafiya — pre-rawi
  (tasis, dakhil, ridf, ridf-e-zaid, qaid), the core **rawi
  (harf-e-rawi: a single anchor letter, not a word)**, post-rawi (vasl,
  khuruj, mazid, nairah) — plus radif. Inter-couplet faults
  (uyūb-e-qafiya): ita, sinad, iqwa, ikfa, shaygan, ghulu. Kinds: muqayyad
  (rawi without a vowel) vs mutlaq (rawi with a vowel). See `references/qafiya_rules.md`.

## Compiled weight alphabet (runtime)

Meters compile from YAML to a deterministic trie/WFST at startup. The
runtime representation is a weight sequence:

* `1` = short syllable (WEIGHT_SHORT)
* `2` = long syllable (WEIGHT_LONG)
* `0` = flexible position (WEIGHT_FLEX, legacy `x`)

The legacy spec alphabet is `=` (long) / `-` (short) / `x` (flexible) with
`/` separating feet and `+` marking the shatr break. Special meters use
placeholder units: `=(=)` (bahr-e-hindi) and `(=)` (bahr-e-zamzama) —
their constraints are per-meter foot counts + greedy foot parsing, not the
pattern string. **Do not** reinterpret these tables from first principles;
they are the verbatim legacy spec (LEGACY_SPEC §2–4).

## Working rules

1. Classical terms are the source of truth; the legacy tables are the
   behavioral oracle. The 32-arkan table is **verified** under standard
   Perso-Urdu `=` (long/2) / `-` (short/1) LTR notation, with the
   trailing `-` representing an overlong sakin-e-za'id (caveat C-4,
   resolved 2026-12-23). Where table and theory seem to disagree, the
   table wins and the disagreement gets a caveat in LEGACY_SPEC §13.
2. Meter names are ambiguous by construction: 15 names occur 2–5 times in
   the 130-meter inventory (e.g. `مُدید مِثمن مِخبون` ×5). Always carry the
   legacy index (`meter_id`) alongside a name.
3. Scoring is two-stage: structural match (feet/order/divergence) first,
   idiomatic preference (ScoringConfig.meter_priors) only as tie-break.
4. Every scan result must expose: zihafat lineage, licenses used (with
   char spans), top-K alternatives, and exact divergences.
5. Rhyme consumes the same `NormalizedLine` tokens + phonology as scansion
   — never re-tokenize for kafiya.
