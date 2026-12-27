# LEGACY SPEC — aruuz-nigar v1 (read-only behavioral contract)

> **Purpose**: this document freezes the observable behavior of the legacy
> engine so the v2 rewrite can be held to it. Source tree (read-only, not a
> git repo — spec pinned to the tree as of 2026-12-23):
>
> * Primary oracle: `/Users/sameer/Downloads/Library/aruuz/aruuz-nigar`
> * Secondary oracle: `/Users/sameer/Downloads/Library/aruuz/Aruuz-Core` (C)
>
> v2 must reproduce v1 behavior **except** where a caveat in §13 says the
> behavior is a known defect. Where this document and the code disagree,
> the code wins and this document must be fixed.

## 1. Repository map (legacy)

| path | responsibility |
|---|---|
| `aruuz/meters.py` | all meter/arkan tables, name↔code maps, `meter_index`, special-meter foot parsers |
| `aruuz/models.py` | mutable `Words` / `Lines` / `Feet` / `LineScansionResult` pipeline objects |
| `aruuz/scansion/core.py` | `Scansion` orchestrator (`error_param=8`, `add_line`, `scan_lines`, `get_scansion`) |
| `aruuz/scansion/word_analysis.py` | vowel/izafat/noon/diacritic predicates |
| `aruuz/scansion/length_scanners.py` | L1S–L5S word-scansion heuristics (1544 lines) |
| `aruuz/scansion/prosodic_rules.py` | line-level license rules (non-idempotent, `_claim_rule`-guarded) |
| `aruuz/scansion/word_scansion_assigner.py` | 3-strategy assignment (DB → heuristic → compound split) |
| `aruuz/scansion/code_assignment.py` | taqti-residue segmentation; word-final vowel+h rules |
| `aruuz/scansion/meter_matching.py` | tree match → prosodic rule order; fuzzy matching |
| `aruuz/scansion/scoring.py` | `MeterResolver` — scoring + dominant-meter resolution |
| `aruuz/tree/code_tree.py`, `pattern_tree.py` | CodeTree/PatternTree matchers |
| `aruuz/database/word_lookup.py`, `config.py` | SQLite word lookup (`ARUUZ_DB_PATH` override) |
| `aruuz/database/aruuz_nigar.db`, `kafiya_index.pkl` | lexicon DB + pickled kafiya index |
| `aruuz/rhyme/` | kafiya/radeef MVP (strict, Urdu-script only) |
| `aruuz/corpus/loader.py` | JSONL corpus loader (Ghalib/Iqbal) |
| `aruuz/utils/text.py`, `araab.py` | `clean_line`/`clean_word`, diacritic removal |
| `app.py`, `web/`, `mcp/` | Flask app + discovery router + HTTP-bridge MCP (forbidden in v2) |
| `corpus/*.jsonl` | 18,214-line corpus |
| `tests/canonical_sher_to_bahr_mapping_data.json` | 12 canonical couplets (golden seed) |

## 2. Code alphabet & notation

* Word/meter code alphabet: `=` (long/2), `-` (short/1), `x`
  (flexible), LTR within each foot. **Caveat C-4 — RESOLVED** (user
  sign-off 2026-12-23): all 32 arkan in §3 are verified correct under
  standard Perso-Urdu `=` / `-` LTR notation; the trailing `-`
  represents an overlong sakin-e-za'id. The compiled runtime weights
  (1/2/0) are defined in `src/aruuz/core/models.py` with the
  cross-reference mapping `-`→1, `=`→2, `x`→0.
* Meter pattern strings: feet separated by `/`; `+` marks the shatr
  (hemistich) break — occurs in 9 of the 130 regular meters
  (indices 3, 6, 15, 17, 20, 21, 30, 31, 79).
* Special meters use placeholder units: bahr-e-hindi `=(=)`,
  bahr-e-zamzama `(=)` — see §4.3.
* `get_scansion()` emits `meter_pattern` as a flat code string
  (e.g. `=-===-===-===-=`) and `feet` as space-separated Urdu arkan
  names.

## 3. Arkan (32) — verbatim table

`NAME_TO_CODE` from `meters.py`; the matcher uses these codes.

| # | ark (legacy Urdu) | code |
|---|---|---|
| 0 | مفعولن | `===` |
| 1 | مستفعلن | `==-=` |
| 2 | مفعول | `==-` |
| 3 | فِعْلن | `==` |
| 4 | فاعلاتن | `=-==` |
| 5 | فاعلاتُ | `=-=-` |
| 6 | فاعلن | `=-=` |
| 7 | مفتَعِلن | `=--=` |
| 8 | فِعْل | `=-` |
| 9 | فِع | `=` |
| 10 | مفاعیلن | `-===` |
| 11 | مفاعیل | `-==-` |
| 12 | فعولن | `-==` |
| 13 | مفاعلن | `-=-=` |
| 14 | فعول | `-=-` |
| 15 | فَعَل | `-=` |
| 16 | فَعِلاتن | `--==` |
| 17 | متَفاعلن | `--=-=` |
| 18 | فَعِلات | `--=-` |
| 19 | فَعِلن | `--=` |
| 20 | مَفاعلاتن | `-=-==` |
| 21 | مفعولاتُ | `===-` |
| 22 | مفاعِلَتن | `-=--=` |
| 23 | مستفعلان | `==-=-` |
| 24 | فاعلاتان | `=-==-` |
| 25 | مفتَعِلان | `=--=-` |
| 26 | مفاعیلان | `-===-` |
| 27 | مفاعلان | `-=-=-` |
| 28 | فَعِلاتان | `--==-` |
| 29 | متَفاعلان | `--=-=-` |
| 30 | مَفاعلاتان | `-=-==-` |
| 31 | مفاعِلَتان | `-=--=-` |

## 4. Meter inventory

Counts: `NUM_METERS=130` (regular, ids 0..129), `NUM_RUBAI_METERS=12`,
`NUM_SPECIAL_METERS=11` (8 hindi + 3 zamzama), `NUM_VARIED_METERS=0`
(7 rows exist but are unused). The C# oracle declares `NUM_METERS=129`
(see caveat C-2).

### 4.1 Regular meters (130)

`id` = legacy index. `usage` = legacy USAGE flag. `+` = shatr break.

| id | bahr (Urdu) | roman | pattern | usage |
|---|---|---|---|---|
| 0 | ہزج مثمن سالم | Hazaj Musamman Sālim | `-===/-===/-===/-===` | 1 |
| 1 | ہزج مثمن محذوف | Hazaj Musamman Maḥdhūf | `-===/-===/-===/-==` | 1 |
| 2 | ہزج مثمن مقبوض | Hazaj Musamman Maqbūz | `-=-=/-=-=/-=-=/-=-=` | 1 |
| 3 | ہزج مثمن اشتر | Hazaj Musamman Ashtar | `=-=/-===+=-=/-===` | 1 |
| 4 | ہزج مثمن مقبوض سالم | Hazaj Musamman Maqbūz Sālim | `-=-=/-===/-=-=/-===` | 1 |
| 5 | ہزج مثمن اخرب مکفوف سالم | Hazaj Musamman Akhrab Makfūf Sālim | `==-/-==-/-==-/-===` | 1 |
| 6 | ہزج مثمن اخرب سالم | Hazaj Musamman Akhrab Sālim | `==-/-===+==-/-===` | 1 |
| 7 | ہزج مثمن اخرب مکفوف محذوف | Hazaj Musamman Akhrab Makfūf Maḥdhūf | `==-/-==-/-==-/-==` | 1 |
| 8 | ہزج مثمن اخرب مکفوف محذوف | Hazaj Musamman Akhrab Makfūf Maḥdhūf | `===/==-/-==-/-==` | 0 |
| 9 | ہزج مثمن اخرب مکفوف محذوف | Hazaj Musamman Akhrab Makfūf Maḥdhūf | `==-/-===/==-/-==` | 0 |
| 10 | ہزج مثمن اخرب مکفوف محذوف | Hazaj Musamman Akhrab Makfūf Maḥdhūf | `==-/-==-/-===/==` | 0 |
| 11 | ہزج مسدس سالم | Hazaj Musaddas Sālim | `-===/-===/-===` | 1 |
| 12 | ہزج مسدس محذوف | Hazaj Musaddas Maḥdhūf | `-===/-===/-==` | 1 |
| 13 | ہزج مسدس اخرب مقبوض محذوف | Hazaj Musaddas Akhrab Maqbūz Maḥdhūf | `==-/-=-=/-==` | 1 |
| 14 | ہزج مسدس اخرم اشتر محذوف | Hazaj Musaddas Akhram Ashtar Maḥdhūf | `===/=-=/-==` | 1 |
| 15 | ہزج مربع اشتر مقبوض مضاعف | Hazaj Murabbaʿ Ashtar Maqbūz Muḍāʿaf | `=-=/-=-=+=-=/-=-=` | 1 |
| 16 | ہزج مربع محذوف | Hazaj Murabbaʿ Maḥdhūf | `-===/-==` | 1 |
| 17 | ہزج مربع محذوف مضاعف | Hazaj Murabbaʿ Maḥdhūf Muḍāʿaf | `-===/-==+-===/-==` | 1 |
| 18 | رجز مثمن سالم | Rajaz Musamman Sālim | `==-=/==-=/==-=/==-=` | 1 |
| 19 | رجز مثمن مطوی | Rajaz Musamman Maṭwī | `=--=/=--=/=--=/=--=` | 1 |
| 20 | رجز مثمن مطوی مخبون | Rajaz Musamman Maṭwī Makhbūn | `=--=/-=-=+=--=/-=-=` | 1 |
| 21 | رجز مثمن مخبون مطوی | Rajaz Musamman Makhbūn Maṭwī | `-=-=/=--=+-=-=/=--=` | 1 |
| 22 | رجز مسدس سالم | Rajaz Musaddas Sālim | `==-=/==-=/==-=` | 1 |
| 23 | رجز مسدس مطوی | Rajaz Musaddas Maṭwī | `=--=/=--=/=--=` | 1 |
| 24 | رمل مثمن سالم | Ramal Musamman Sālim | `=-==/=-==/=-==/=-==` | 1 |
| 25 | رمل مثمن محذوف | Ramal Musamman Maḥdhūf | `=-==/=-==/=-==/=-=` | 1 |
| 26 | رمل مثمن سالم مخبون محذوف | Ramal Musamman Sālim Makhbūn Maḥdhūf | `=-==/--==/--==/--=` | 1 |
| 27 | رمل مثمن سالم مخبون محذوف | Ramal Musamman Sālim Makhbūn Maḥdhūf | `--==/--==/--==/--=` | 1 |
| 28 | رمل مثمن مخبون محذوف مقطوع | Ramal Musamman Makhbūn Maḥdhūf Maqṭūʿ | `=-==/--==/--==/==` | 1 |
| 29 | رمل مثمن مخبون محذوف مقطوع | Ramal Musamman Makhbūn Maḥdhūf Maqṭūʿ | `--==/--==/--==/==` | 1 |
| 30 | رمل مثمن مشکول | Ramal Musamman Mashkūl | `--=-/=-==+--=-/=-==` | 1 |
| 31 | رمل مثمن مشکول مسکّن | Ramal Musamman Mashkūl Muskann | `==-/=-==+==-/=-==` | 1 |
| 32 | رمل مثمن مخبون | Ramal Musamman Makhbūn | `--==/--==/--==/--==` | 1 |
| 33 | رمل مسدس سالم | Ramal Musaddas Sālim | `=-==/=-==/=-==` | 1 |
| 34 | رمل مسدس محذوف | Ramal Musaddas Maḥdhūf | `=-==/=-==/=-=` | 1 |
| 35 | رمل مسدس مخبون محذوف | Ramal Musaddas Makhbūn Maḥdhūf | `=-==/--==/--=` | 1 |
| 36 | رمل مسدس مخبون محذوف مسکن | Ramal Musaddas Makhbūn Maḥdhūf Muskann | `=-==/--==/==` | 1 |
| 37 | رمل مسدس مخبون محذوف | Ramal Musaddas Makhbūn Maḥdhūf | `--==/--==/--=` | 1 |
| 38 | رمل مسدس مخبون محذوف مسکن | Ramal Musaddas Makhbūn Maḥdhūf Muskann | `--==/--==/==` | 1 |
| 39 | رمل مسدس مخبون | Ramal Musaddas Makhbūn | `--==/--==/--==` | 1 |
| 40 | متقارب مثمن سالم | Mutaqārib Musamman Sālim | `-==/-==/-==/-==` | 1 |
| 41 | متقارب مثمن سالم مضاعف | Mutaqārib Musamman Sālim Muḍāʿaf | `-==/-==/-==/-==/-==/-==/-==/-==` | 1 |
| 42 | متقارب مثمن محذوف | Mutaqārib Musamman Maḥdhūf | `-==/-==/-==/-=` | 1 |
| 43 | متقارب مثمن اثرم مقبوض | Mutaqārib Musamman Athram Maqbūz | `=-/-=-/-=-/-==` | 1 |
| 44 | متقارب مثمن اثرم مقبوض محذوف | Mutaqārib Musamman Athram Maqbūz Maḥdhūf | `=-/-=-/-=-/-=` | 1 |
| 45 | متقارب مثمن اثرم مقبوض مضاعف | Mutaqārib Musamman Athram Maqbūz Muḍāʿaf | `=-/-=-/-=-/-=-/-=-/-=-/-=-/-=` | 1 |
| 46 | متقارب مثمن اثرم مقبوض محذوف مضاعف | Mutaqārib Musamman Athram Maqbūz Maḥdhūf Muḍāʿaf | `=-/-=-/-=-/-=-/-=-/-=-/-=-/-==` | 1 |
| 47 | متقارب مسدس سالم | Mutaqārib Musaddas Sālim | `-==/-==/-==` | 1 |
| 48 | متقارب مسدس محذوف | Mutaqārib Musaddas Maḥdhūf | `-==/-==/-=` | 1 |
| 49 | متقارب مربع اثلم سالم مضاعف | Mutaqārib Murabbaʿ Athlam Sālim Muḍāʿaf | `==/-==/==/-==` | 1 |
| 50 | متدارک مثمن سالم | Mutadārik Musamman Sālim | `=-=/=-=/=-=/=-=` | 1 |
| 51 | متدارک مثمن مخبون | Mutadārik Musamman Makhbūn | `--=/--=/--=/--=` | 1 |
| 52 | متدارک مثمن مخبون مضاعف | Mutadārik Musamman Makhbūn Muḍāʿaf | `--=/--=/--=/--=/--=/--=/--=/--=` | 1 |
| 53 | متدارک مثمن سالم مقطوع | Mutadārik Musamman Sālim Maqṭūʿ | `=-=/=-=/=-=/--=` | 1 |
| 54 | متدارک مسدس سالم | Mutadārik Musaddas Sālim | `=-=/=-=/=-=` | 1 |
| 55 | متدارک مربع مخلع مضاعف | Mutadārik Murabbaʿ Makhlaʿ Muḍāʿaf | `=-=/-=/=-=/-=` | 1 |
| 56 | کامل مثمن سالم | Kāmil Musamman Sālim | `--=-=/--=-=/--=-=/--=-=` | 1 |
| 57 | کامل مسدس سالم | Kāmil Musaddas Sālim | `--=-=/--=-=/--=-=` | 1 |
| 58 | وافر مثمن سالم | Wāfir Musamman Sālim | `-=--=/-=--=/-=--=/-=--=` | 1 |
| 59 | وافر مسدس سالم | Wāfir Musaddas Sālim | `-=--=/-=--=/-=--=` | 1 |
| 60 | وافر مسدس مقطوف | Wāfir Musaddas Maqṭūf | `-=--=/-=--=/-==` | 1 |
| 61 | مضارع مثمن سالم | Muḍāriʿ Musamman Sālim | `-===/=-==/-===/=-==` | 1 |
| 62 | مضارع مثمن مکفوف محذوف | Muḍāriʿ Musamman Makfūf Maḥdhūf | `-==-/=-=-/-==-/=-=` | 1 |
| 63 | مضارع مثمن اخرب | Muḍāriʿ Musamman Akhrab | `==-/=-==/==-/=-==` | 1 |
| 64 | مضارع مثمن اخرب مکفوف محذوف | Muḍāriʿ Musamman Akhrab Makfūf Maḥdhūf | `==-/=-=-/-==-/=-=` | 1 |
| 65 | مضارع مثمن اخرب محذوف | Muḍāriʿ Musamman Akhrab Maḥdhūf | `==-/=-==/==-/=-=` | 1 |
| 66 | مضارع مسدس اخرب مکفوف | Muḍāriʿ Musaddas Akhrab Makfūf | `==-/=-=-/-===` | 1 |
| 67 | مجتث مثمن سالم | Mujtathth Musamman Sālim | `==-=/=-==/==-=/=-==` | 1 |
| 68 | مجتث مثمن مخبون | Mujtathth Musamman Makhbūn | `-=-=/--==/-=-=/--==` | 1 |
| 69 | مجتث مثمن مخبون | Mujtathth Musamman Makhbūn | `-=-=/===/-=-=/--==` | 1 |
| 70 | مجتث مثمن مخبون | Mujtathth Musamman Makhbūn | `-=-=/--==/-=-=/===` | 1 |
| 71 | مجتث مثمن مخبون | Mujtathth Musamman Makhbūn | `-=-=/===/-=-=/===` | 1 |
| 72 | مجتث مثمن مخبون محذوف | Mujtathth Musamman Makhbūn Maḥdhūf | `-=-=/--==/-=-=/--=` | 1 |
| 73 | مجتث مثمن مخبون محذوف | Mujtathth Musamman Makhbūn Maḥdhūf | `-=-=/===/-=-=/--=` | 1 |
| 74 | مجتث مثمن مخبون محذوف مسکن | Mujtathth Musamman Makhbūn Maḥdhūf Muskann | `-=-=/--==/-=-=/==` | 1 |
| 75 | مجتث مثمن مخبون محذوف مسکن | Mujtathth Musamman Makhbūn Maḥdhūf Muskann | `-=-=/===/-=-=/==` | 1 |
| 76 | مجتث مسدس مخبون | Mujtathth Musaddas Makhbūn | `-=-=/--==/-=-=` | 1 |
| 77 | مجتث مسدس مخبون | Mujtathth Musaddas Makhbūn | `-=-=/===/-=-=` | 1 |
| 78 | منسرح مثمن سالم | Munsariḥ Musamman Sālim | `==-=/===-/==-=/===-` | 1 |
| 79 | منسرح مثمن مطوی مکسوف | Munsariḥ Musamman Maṭwī Maksūf | `=--=/=-=+=--=/=-=` | 1 |
| 80 | منسرح مثمن مطوی منحور | Munsariḥ Musamman Maṭwī Manḥūr | `=--=/=-=-/=--=/=` | 1 |
| 81 | منسرح مسدس مطوی مکسوف | Munsariḥ Musaddas Maṭwī Maksūf | `=--=/=-=/=--=` | 1 |
| 82 | مقتضب مثمن سالم | Muqtaḍab Musamman Sālim | `===-/==-=/===-/==-=` | 1 |
| 83 | مقتضب مثمن مطوی | Muqtaḍab Musamman Maṭwī | `=-=-/=--=/=-=-/=--=` | 1 |
| 84 | سریع مسدس سالم | Sarīʿ Musaddas Sālim | `==-=/==-=/===-` | 1 |
| 85 | سریع مسدس مطوی مکسوف | Sarīʿ Musaddas Maṭwī Maksūf | `=--=/=--=/=-=` | 1 |
| 86 | سریع مسدس مخبون مکسوف | Sarīʿ Musaddas Makhbūn Maksūf | `==-=/==-=/-==` | 1 |
| 87 | خفیف مثمن سالم | Khafīf Musamman Sālim | `=-==/==-=/=-==/==-=` | 1 |
| 88 | خفیف مسدس سالم | Khafīf Musaddas Sālim | `=-==/==-=/=-==` | 1 |
| 89 | خفیف مسدس مخبون | Khafīf Musaddas Makhbūn | `--==/-=-=/--==` | 1 |
| 90 | خفیف مسدس مخبون محذوف | Khafīf Musaddas Makhbūn Maḥdhūf | `=-==/-=-=/--=` | 0 |
| 91 | خفیف مسدس مخبون محذوف | Khafīf Musaddas Makhbūn Maḥdhūf | `--==/-=-=/--=` | 0 |
| 92 | خفیف مسدس مخبون محذوف مقطوع | Khafīf Musaddas Makhbūn Maḥdhūf Maqṭūʿ | `=-==/-=-=/==` | 0 |
| 93 | خفیف مسدس مخبون محذوف مقطوع | Khafīf Musaddas Makhbūn Maḥdhūf Maqṭūʿ | `--==/-=-=/==` | 1 |
| 94 | خفیف مسدس سالم مخبون محجوف | Khafīf Musaddas Sālim Makhbūn Maḥjūf | `=-==/-=-=/=` | 0 |
| 95 | خفیف مسدس مخبون محجوف | Khafīf Musaddas Makhbūn Maḥjūf | `--==/-=-=/=` | 1 |
| 96 | طویل مثمن سالم | Ṭawīl Musamman Sālim | `-===/-==/-===` | 0 |
| 97 | طویل مثمن سالم مقبوض | Ṭawīl Musamman Sālim Maqbūz | `-==/-===/-==/-=-=` | 1 |
| 98 | طویل مثمن مقبوض | Ṭawīl Musamman Maqbūz | `-==/-=-=/-==/-=-=` | 0 |
| 99 | مدید مثمن سالم | Madīd Musamman Sālim | `=-==/=-=/=-==/=-=` | 1 |
| 100 | مدید مثمن مخبون | Madīd Musamman Makhbūn | `--==/--=/--==/--=` | 1 |
| 101 | مدید مثمن مخبون | Madīd Musamman Makhbūn | `--==/==/--==/--=` | 1 |
| 102 | مدید مثمن مخبون | Madīd Musamman Makhbūn | `===/--=/--==/--=` | 1 |
| 103 | مدید مثمن مخبون | Madīd Musamman Makhbūn | `--==/--=/===/--=` | 1 |
| 104 | مدید مثمن مخبون | Madīd Musamman Makhbūn | `--==/--=/--==/==` | 1 |
| 105 | مدید مثمن سالم مخبون | Madīd Musamman Sālim Makhbūn | `=-==/--=/=-==/--=` | 1 |
| 106 | بسیط مثمن سالم | Basīṭ Musamman Sālim | `==-=/=-=/==-=/=-=` | 1 |
| 107 | بسیط مثمن مخبون | Basīṭ Musamman Makhbūn | `-=-=/--=/-=-=/--=` | 1 |
| 108 | قریب مسدس سالم | Qarīb Musaddas Sālim | `-===/-===/=-==` | 1 |
| 109 | قریب مسدس اخرب مکفوف | Qarīb Musaddas Akhrab Makfūf | `==-/-==-/=-==` | 1 |
| 110 | جدید مسدس سالم | Jadīd Musaddas Sālim | `=-==/=-==/==-=` | 1 |
| 111 | جدید مسدس مخبون | Jadīd Musaddas Makhbūn | `--==/--==/-=-=` | 1 |
| 112 | مشاکل مسدس سالم | Mushākil Musaddas Sālim | `=-==/-===/-===` | 1 |
| 113 | مشاکل مسدس مکفوف محذوف | Mushākil Musaddas Makfūf Maḥdhūf | `=-=-/-==-/-==` | 1 |
| 114 | جمیل مثمن سالم | Jamīl Musamman Sālim | `-=-==/-=-==/-=-==/-=-==` | 1 |
| 115 | ہزج مربع اشتر | Hazaj Murabbaʿ Ashtar | `=-=/-===` | 1 |
| 116 | ہزج مربع اشتر مقبوض | Hazaj Murabbaʿ Ashtar Maqbūz | `=-=/-=-=` | 1 |
| 117 | ہزج مربع سالم | Hazaj Murabbaʿ Sālim | `-===/-===` | 1 |
| 118 | ہزج مربع مقبوض | Hazaj Murabbaʿ Maqbūz | `-=-=/-=-=` | 1 |
| 119 | ہزج مثمن مقبوض محذوف | Hazaj Musamman Maqbūz Maḥdhūf | `-=-=/-=-=/-=-=/-=` | 1 |
| 120 | رمل مسدس مخبون | Ramal Musaddas Makhbūn | `=-==/--==/--==` | 1 |
| 121 | ہزج مربع سالم | Hazaj Murabbaʿ Sālim | `-===/-===` | 1 |
| 122 | رمل مربع سالم | Ramal Murabbaʿ Sālim | `=-==/=-==` | 0 |
| 123 | ہزج مربع محذوف | Hazaj Murabbaʿ Maḥdhūf | `=-==/=-=` | 0 |
| 124 | متقارب مربع سالم | Mutaqārib Murabbaʿ Sālim | `-==/-==` | 0 |
| 125 | کامل مربع سالم | Kāmil Murabbaʿ Sālim | `--=-=/--=-=` | 0 |
| 126 | طویل مربع سالم | Ṭawīl Murabbaʿ Sālim | `-==/-===` | 1 |
| 127 | مدید مربع سالم | Madīd Murabbaʿ Sālim | `=-==/=-=` | 1 |
| 128 | ہزج مثمن سالم مضاعف | Hazaj Musamman Sālim Muḍāʿaf | `-===/-===/-===/-===/-===/-===/-===/-===` | 1 |
| 129 | جمیل مربع سالم | Jamīl Murabbaʿ Sālim | `-=-==/-=-==` | 1 |

### 4.2 Rubāʿī meters (12)

All rubāʿī results report legacy id `-2` (shared with special meter
`k=0` — caveat C-13).

| idx | bahr (Urdu) | pattern |
|---|---|---|
| 0 | ہزج مثمّن اخرب مکفوف مجبوب | `==-/-==-/-==-/-=` |
| 1 | ہزج مثمّن اخرب مکفوف ابتر | `==-/-==-/-===/=` |
| 2 | ہزج مثمّن اخرب مقبوض ابتر | `==-/-=-=/-===/=` |
| 3 | ہزج مثمّن اخرب مقبوض مکفوف مجبوب | `==-/-=-=/-==-/-=` |
| 4 | ہزج مثمّن اخرم اشتر مکفوف مجبوب | `===/=-=/-==-/-=` |
| 5 | ہزج مثمّن اخرم اشتر ابتر | `===/=-=/-===/=` |
| 6 | ہزج مثمّن اخرب اخرم ابتر | `==-/-===/===/=` |
| 7 | ہزج مثمّن اخرب مجبوب | `==-/-===/==-/-=` |
| 8 | ہزج مثمّن اخرم اخرب مجبوب | `===/===/==-/-=` |
| 9 | ہزج مثمّن اخرم ابتر | `===/===/===/=` |
| 10 | ہزج مثمّن اخرم اخرب ابتر | `===/==-/-===/=` |
| 11 | ہزج مثمّن اخرم اخرب مکفوف مجبوب | `===/==-/-==-/-=` |

### 4.3 Special meters (11) — bahr-e-hindi (8) + bahr-e-zamzama (3)

Special index `k` (0..10) → legacy result id `-2 - k`.

**Hindi meters** (`hindi_feet`): the pattern string is a placeholder
(`=(=)` units). Matching is a **greedy foot parse** of the line's code
string with the ordered pattern list
`["==", "=-", "-==", "-=-", "-=", "=", "==-", "-==-"]`
(first match wins, one position advanced per match − 1), mapped to foot
names `["فعلن", "فعْل", "فعولن", "فعول", "فَعَل", "فع", "فعْلان", "فعولان"]`.
The trailing `-` of the code is stripped first, and the parse only
succeeds if the foot count equals the meter's expected count
(index → count: 0→8, 1→6, 2→8, 3→4, 4→4, 5→3, 6→6, 7→2).

**Zamzama meters** (`zamzama_feet`): the code is parsed strictly as
repeated `--=` (→ `فَعِلن`) or `==` (→ `فعْلن`) units; any deviation
breaks the parse.

| k | bahr (Urdu) | pattern |
|---|---|---|
| 0 | بحرِ ہندی/ متقارب مثمن مضاعف | `=(=)/=(=)/=(=)/=(=)/=(=)/=(=)/=(=)/=` |
| 1 | بحرِ ہندی/ متقارب مسدس مضاعف | `=(=)/=(=)/=(=)/=(=)/=(=)/=` |
| 2 | بحرِ ہندی/ متقارب اثرم مقبوض محذوف مضاعف | `=(=)/=(=)/=(=)/=(=)/=(=)/=(=)/=(=)/==` |
| 3 | بحرِ ہندی/ متقارب مربع مضاعف | `=(=)/=(=)/=(=)/=` |
| 4 | بحرِ ہندی/ متقارب اثرم مقبوض محذوف | `=(=)/=(=)/=(=)/==` |
| 5 | بحرِ ہندی/ متقارب مثمن محذوف | `=(=)/=(=)/=` |
| 6 | بحرِ ہندی/ متقارب مسدس محذوف | `=(=)/=(=)/=(=)/=(=)/=(=)/==` |
| 7 | بحرِ ہندی/ متقارب مربع محذوف | `=(=)/=(=)` |
| 8 | بحرِ زمزمہ/ متدارک مثمن مضاعف | `(=)=/(=)=/(=)=/(=)=/(=)=/(=)=/(=)=/(=)=` |
| 9 | بحرِ زمزمہ/ متدارک مسدس مضاعف | `(=)=/(=)=/(=)=/(=)=/(=)=/(=)=` |
| 10 | بحرِ زمزمہ/ متدارک مربع مضاعف | `(=)=/(=)=/(=)=/(=)` |

### 4.4 Duplicated meter names (structural ambiguity)

`meter_index(name)` returns **all** indices sharing a name; the matcher
and scorer therefore treat a name as a *set* of meter hypotheses:

| name | count | legacy ids |
|---|---|---|
| خفیف مسدس مخبون محذوف | 2 | 90, 91 |
| خفیف مسدس مخبون محذوف مقطوع | 2 | 92, 93 |
| رمل مثمن سالم مخبون محذوف | 2 | 26, 27 |
| رمل مثمن مخبون محذوف مقطوع | 2 | 28, 29 |
| رمل مسدس مخبون | 2 | 39, 120 |
| رمل مسدس مخبون محذوف | 2 | 35, 37 |
| رمل مسدس مخبون محذوف مسکن | 2 | 36, 38 |
| مجتث مثمن مخبون | 4 | 68, 69, 70, 71 |
| مجتث مثمن مخبون محذوف | 2 | 72, 73 |
| مجتث مثمن مخبون محذوف مسکن | 2 | 74, 75 |
| مجتث مسدس مخبون | 2 | 76, 77 |
| مدید مثمن مخبون | 5 | 100, 101, 102, 103, 104 |
| ہزج مثمن اخرب مکفوف محذوف | 4 | 7, 8, 9, 10 |
| ہزج مربع سالم | 2 | 117, 121 |
| ہزج مربع محذوف | 2 | 16, 123 |

Consequences: (a) any consumer that keys on names alone is ambiguous —
v2 meters carry both `slug` and `legacy_id`; (b) the golden set should
prefer `expected_meter_id` over `expected_meter` when the name is
duplicated (see `tests/golden/README.md`).

### 4.5 Unused "varied" meters (7)

Present in the tables (`METERS_VARIED`), `NUM_VARIED_METERS=0` — the
matcher never uses them.

| idx | bahr (Urdu) | pattern |
|---|---|---|
| 0 | خفیف مسدّس مخبون محذوف مقطوع | `--==/-=-=/==` |
| 1 | خفیف مسدّس مخبون محذوف | `--==/-=-=/--=` |
| 2 | رمل مسدّس مخبون محذوف مقطوع | `--==/--==/==` |
| 3 | رمل مسدّس مخبون محذوف | `--==/--==/--=` |
| 4 | رمل مثمّن مخبون محذوف مقطوع | `--==/--==/--==/==` |
| 5 | رمل مثمّن مخبون محذوف | `--==/--==/--==/--=` |
| 6 | رمل مسدس مخبون | `--==/--==/--==` |

## 5. Meter categories & id conventions

* Regular: 0..129 (`METERS[i]` ↔ `METER_NAMES[i]` ↔ `METER_ROMAN[i]`).
* Rubāʿī: 12 meters, all reported as id `-2`.
* Special: 11 meters, reported as `-2 - k`.
* `METER_IDS` (length 129) is a legacy external-id array (C# origin) that
  does **not** index 1:1 with `METERS` — see caveat C-2.
* `USAGE` (length 151) gates traversal order (usage==1 before usage==0,
  rubāʿī last); its length is 2 short of the 153 meters — see C-3.

## 6. Normalization & tokenization

* `clean_line`: strips the `_STRIP_CHARS` list verbatim (`,` `"` `*` `'`
  `-` `۔` `،` `?` `!` `ؔ` `؟` `‘` `(` `)` `؛` `;` `\u200B` `\u200C`
  `\u200D` `\uFEFF` `.` `ؒ` `؎` `=` `ؑ` `ؓ` `\uFDFD` `\uFDFA` `:` `’`).
* `clean_word`: final `ئ` → `یٔ`; `ا`+madd(`\u0653`) → `آ`;
  `\u06C2` (ۂ) → `ہ`+izafat.
* `remove_araab`: strips 12 diacritics (shadd, fatha, sukūn, fathatān,
  kasra, damma, kasratān, zabar variants, do-zabar, do-zer, izafat
  `\u0654`).
* `Lines(line)`: `clean_line` → split on `[, ]+` (regex) →
  `ProsodicRules.preprocess_nasal_coda` (splits a nasal coda before a
  stop consonant, e.g. `جھانکتے` → `جھانک` + `تے`) → `clean_word` per
  word → keep words with length > 0. **Caveat C-9**: the comma is a word
  delimiter *after* punctuation stripping.
* `Words.__post_init__` caches profile fields (`word_no_araab`,
  `starts_with_madd`, `contains_internal_noon`, ...); setting `.word`
  re-caches. This mutable state is a forbidden pattern in v2.

## 7. Word scansion assignment

3 strategies, in order:

1. **Database** (`WordLookup`): exact match on `word_no_araab` in
   `mastertable`; returns `Taqti` (+ `Taqti2`/`Taqti3` for varied/plural
   rows in `exceptions`/`plurals`). Special rule: 3-letter words ending in
   `ال` get a DB variation lookup.
2. **Heuristic** (`length_scanners`): dispatched by word length
   (`length_one_scan` … `length_five_scan`) plus `noon_ghunna`.
   Diacritic-driven priority trees with آ-prefix splits. Known
   word-specific hacks (C-6): `ھ+ی` early-exit `-=`, ب-specific L5S rules
   (ب+ر/ن/غ), آ split positions, and the `روکیے` alternate
   (`==-` kept, `=-=` offered as an extra reading).
3. **Compound split**: split position chosen to satisfy a meter foot;
   both halves scanned independently. `compound_split_position` records
   it.

Plural heuristics: 6 patterns for `-ات` / `-ان` / `-ی` endings
(`word_scansion_assigner`).

`code_assignment`: taqti-residue segmentation; word-final vowel+h rule —
Arabic word ending in vowel+h → `=`, Persian word ending in `ا` → `=`,
otherwise → `x`.

`is_vowel_plus_h` = {ا ی ے و ہ ؤ}; `is_izafat` markers = `ً` (U+0650),
`ٌ` (U+0654), `ۂ` (U+06C2); `contains_noon` = noon before the final
position.

## 8. Prosodic rules (line level)

Applied **in fixed order**: Al → Izafat → Ataf → Grafting →
FinalVowelWeakening.

* **Al**: ال-prefix absorption (joining the article to the word's code).
* **Izafat**: izafat kasra realized/absorbed in scansion.
* **Ataf**: و-conjunction handling.
* **Grafting**: word grafting / وصال الف.
* **FinalVowelWeakening**: final-vowel weakening, with a **hardcoded
  auxiliary-verb blocklist** {ہے, ہوں, تھا, تھی, تھے} (C-7).
* Nasal-coda split runs at tokenization (§6).

**Non-idempotency (C-5)**: rules rewrite word codes in place; each rule
records itself in `Lines.prosodic_rules_applied` (the `_claim_rule`
guard) and refuses a second application on the same line. v2 must model
licenses as *declarative, re-appliable* transformations (invariant 2/3)
while matching legacy output on the golden set.

## 9. Matching pipeline

* `CodeTree` (word codes → tree) + `PatternTree` (meter patterns) drive
  the match; `error_param=8` (C-10) bounds fuzzy deviation.
* Meter traversal order: `usage==1` meters first, then `usage==0`, then
  rubāʿī.
* Fuzzy mode (`fuzzy=True`): Levenshtein-based with 4 `~`-variants of the
  pattern; `LineScansionResultFuzzy` carries per-word error flags.
* Free-verse mode returns empty results (no meter constraint).
* After tree matching, prosodic rules are applied per the order in §8.

## 10. Scoring & resolution

`MeterResolver` (stateless static methods):

* `calculate_score(meter_name, line_feet)` — per meter *variant* (a name
  maps to multiple patterns via `meter_index`), requires equal foot
  length, scores the count of feet matching **in order** against the best
  variant.
* Dominant resolution: meters are grouped by (name, score); ties are
  broken by `METER_PREFERENCE` (idiomatic likelihood, tie-break only):

  | key (legacy Urdu name) | weight |
  |---|---|
  | رمل مثمن محذوف | 3.0 |
  | رمل مثمن | 2.5 |
  | ہزج مثمن | 2.0 |
  | کامل | 1.5 |
  | منسرح مثمن مطوی مکسوف | 1.0 |

  **Caveat C-8**: these keys are used verbatim; where a key matches no
  `METER_NAMES` entry, the tie-break silently yields 0.0.

  **v2 note**: `ScoringConfig.meter_priors` is *empty* by default and is
  keyed strictly by ASCII `Meter.slug`; the table above is reference
  documentation of the legacy behavior only, not a v2 default (C-8).
* `scan_lines()` resolves a *dominant* meter per batch and returns only
  matching results, all flagged `is_dominant=True`.
* `get_scansion()` (the "kitchen sink") returns per-line **all**
  candidates with `is_default` set from the poem-dominant bahr, plus
  `poem_dominant_bahrs`, `poem_dominant_bahrs_info`, `num_lines`,
  `fuzzy_mode`, `free_verse_mode`, `error_param`. Candidate fields:
  `meter_name`, `meter_roman`, `feet`, `feet_list`, `word_codes`
  (word/code/explanation), `full_code`, `meter_pattern`, `is_default`,
  `meter_id`.

## 11. Database

SQLite `aruuz_nigar.db` (path: `ARUUZ_DB_PATH` env, else next to
`database/config.py`):

| table | rows | columns |
|---|---|---|
| `mastertable` | 79,943 | ID, Word, Muarrab, Taqti, Language, isVaried, isPlural (blobs `\x00`) |
| `exceptions` | 838 | id, Word, Taqti, Taqti2, Taqti3 |
| `plurals` | 12,361 | ID, Word, Muarrab, Taqti (FK → mastertable.ID) |
| `variations` | 3,206 | ID, Word, Muarrab, Taqti, Language (ID → mastertable.ID) |

`WordLookup` mirrors the C# `findWord()`: normalized lookup, returns code
+ taqti; `kafiya_index.pkl` (pickled dict) is the legacy kafiya index —
v2 replaces both with the read-only indexed SQLite in `data/`.

Legacy rhyme (`aruuz/rhyme/`, `check_kafiya`) compares written suffixes, so it
knows no harf-e-rawi, vowels or named faults. On the 510 ghazals of
`tests/golden/qafiya.jsonl` it accepts 411; the verdicts are in
`qafiya_baseline.jsonl`.

## 12. Corpus

`corpus/kulliyat-e-ghalib.jsonl` (8,745 lines) +
`corpus/kulliyat-e-iqbal.jsonl` (9,469 lines) = 18,214 misras (nusakh,
Zenodo DOI 10.5281/zenodo.25534149). Fields per line: `text`,
`corpus_id`, `xml_id`, `poem_id`, `poem_title`, `couplet_id`,
`couplet_n`, `line_n`, `genre`, `radif`, `section`, ...

## 13. Known caveats (v2 may deviate only here)

* **C-1** — duplicate meter names (15 names, up to 5× — §4.4). v2: slug +
  legacy_id disambiguate.
* **C-2** — `METER_IDS` has 129 entries vs 130 names/patterns (off-by-one,
  C# origin). v2 ignores `METER_IDS`.
* **C-3** — `USAGE` has 151 entries vs 153 meters (2 short). v2: default
  `usage=1` where the flag is missing; document any mismatch found.
* **C-4 — RESOLVED (2026-12-23, user sign-off)** — glyph↔mora
  correspondence verified: all 32 arkan are correct under standard
  Perso-Urdu `=` (long/2) / `-` (short/1) LTR notation, with the
  trailing `-` representing an overlong sakin-e-za'id. v2 uses the
  tables verbatim.
* **C-5** — non-idempotent prosodic rules needing `_claim_rule` guards.
  v2: declarative licenses.
* **C-6** — hardcoded word-specific hacks (L5S ب+ر/ن/غ, `ھ+ی` early exit,
  آ split positions, `روکیے` alternate). v2: data-driven in `data/`.
* **C-7** — auxiliary-verb blocklist {ہے, ہوں, تھا, تھی, تھے} hardcoded
  in FinalVowelWeakening. v2: lexicon-flagged auxiliaries.
* **C-8** — `METER_PREFERENCE` keys may match no meter name (silent 0.0).
  v2: priors keyed by slug, validated at compile time.
* **C-9** — `Lines` splits on `[, ]+` after `clean_line` (commas as word
  delimiters). v2: tokenization must reproduce the *observable* split on
  the golden set; the design may differ.
* **C-10** — `error_param=8` magic number. v2: `ScoringConfig.max_edit_distance`.
* **C-11** — legacy `AGENTS.md` contains Windows worktree paths; ignore.
* **C-12** — name→index ambiguity is structural (`meter_index` returns a
  list); the scorer treats a name as a hypothesis *set*. v2 inherits this
  via `legacy_id` + `slug`.
* **C-13** — id `-2` is overloaded: every rubāʿī meter reports `-2`, and so
  does special meter `k=0` (bahr-e-hindi, `-2 - 0`; see
  `meter_matching.py:181,199`). The baseline contains both. Consumers must
  not infer the category from `-2`; v2 keys on `slug` + `category`, and
  golden entries for these meters must match by name, not
  `expected_meter_id`.
* **C-14** — legacy bug: `golden|12` (آہ کو چاہیے اک عمر اثر ہونے تک)
  returns "No meter match found"; the correct bahr is رمل مثمن مخبون محذوف
  مقطوع (`=-==/--==/--==/==`). That scansion needs the final ye of چاہیے
  short before alif (اک), which legacy refuses. The restriction has no basis:
  Pritchett's *Urdu Meter: A Practical Handbook* §2.2 calls a word-final
  consonant + ye "almost always flexible", with no condition on the next
  word, and her site gives this ghazal the meter `=-==/--==/--==/==` (G5).
  v2 allows the shortening before any word except the auxiliaries of C-7
  (user ruling 2026-12-23) and matches the line.
* **C-15** — legacy bug: the nasal-coda split detaches what follows the stop.
  An izafat kasra left alone (بانگِ) was dropped, and an aspirate was cut in
  two (آنکھ → آنک + ھ). v2 keeps both with their word.
* **C-16** — input the legacy cleaner does not know: `ۀ` (U+06C0), `ﷲ`, curly
  quotes, guillemets and the honorific mark U+0610. Legacy left them in the
  word, which then got a wrong or an empty code. v2 normalizes or strips them.
* **C-17** — some legacy matches rest on words whose code came out empty and
  so were skipped. v2 always gives a word at least one syllable, so it does
  not reproduce those matches.
* **C-18** — two mistakes in the regular meter table, corrected in v2 (user
  ruling 2026-12-23). Id 96 (طویل مثمن سالم) has three feet, `-===/-==/-===`;
  v2 restores the missing first فعولن: `-==/-===/-==/-===`. Id 123 is named
  ہزج مربع محذوف but its feet `=-==/=-=` are ramal; v2 names it رمل مربع محذوف.
  v2 also adds three meters from Pritchett's handbook that legacy lacks:
  متدارک مثمن سالم مضاعف, متدارک مثمن مقطوع محذوف and متقارب مسدس مقبوض اثلم
  مضاعف (now متدارک مثمن احذّ for the second). They have no legacy id.
* **C-19** — names corrected after the user's zihafat review (2026-12-23);
  legacy names still resolve. Id 55 مخلع → مرفوع (رفع on فاعلن), ids 94–95
  محجوف → مجحوف (from جحف), id 119 محذوف → مجبوب (it ends in فَعَل). The foot
  legacy spells فِعْل (`=-`) is فَعْلُ in v2.
* **C-20** — dictionary weights and the nasal split corrected (user ruling
  2026-12-23: جلوہ is `=x`). (a) Legacy makes every two-letter syllable group
  flexible; v2 makes a closed one (جَل) long (for open ones see C-22). A noon before an aspirate in a word that is neither Arabic nor Persian
  (اندھیرے) stays flexible, because it may only nasalize. (b) Legacy keeps the
  final he of Arabic words long; v2 makes it flexible after a zabar
  (he-e-mukhtafi: جَلْوَہ) and long where it is pronounced (تَوَجُّہ). (c) The nasal
  split no longer cuts after an opening alif (انجمن) or leaves one consonant
  alone (آنگن).
* **C-21** — ids 31 (رمل مثمن مشکول مسکّن) and 63 (مضارع مثمن اخرب) have the
  same pattern. Legacy prefers 31; v2 prefers 63 (user ruling 2026-12-23, after
  the Pritchett set) by giving 31 `usage: 0`. Both stay among the candidates.
* **C-22** — in a dictionary word only a final vowel can shorten (user ruling
  2026-12-23): نالہ is `=x`, where legacy has `xx`. A silent he inside a compound
  stays flexible.
* **C-23** — words that no dictionary has are cut into syllables by
  `scansion/spelling.py`, not by the legacy tables, which stop at five letters.
  The usual cut of each consonant cluster was counted over the lexicon; other
  cuts are alternatives. A final vowel or he is flexible. Two known words
  written together win over the spelling only if both have four letters or
  more. ئے after a known word is its izafat (تمنائے).
* **C-24** — legacy dictionary entries whose syllable split has other letters
  than the word (غریبوں as غَربی + بوں) are weighed from their marks. Entries that
  only say `NF` are dropped. Reviewed corrections are in `data/corrections.yaml`;
  only approved rows count.
* **C-25** — hamza-izafat after a silent he adds a syllable to a word that ends
  short: سلسلہ is `=--` (user ruling 2026-12-23) and سلسلۂ is `=--x`; legacy
  makes it `=-x`.
* **C-26** — a waw that carries the izafat itself is a consonant (user ruling
  2026-12-23): پرتوِ is par-ta-ve, `=-x`. A long waw takes ئے instead; legacy's
  `==x` stays as an alternative.
* **C-27** — a medial noon-e-ghunna after a short vowel is not counted: سنوار is
  `-=-` (user ruling 2026-12-23). The spelling does not show it (انوار is
  `==-`), so the lexicon decides, with ن٘ in `corrections.yaml`. A word that is
  not in the lexicon keeps the counted reading first and gets the other as an
  alternative (license `nun-e-ghunna`), only after an opening consonant other
  than alif and before a stop, a sibilant or a consonantal waw.
* **C-28** — the legacy Al rule fires only if the word before ال ends in a
  *written* zabar or pesh, splits no single token (دارالسلام), doubles the last
  consonant of every two-consonant word (مِن like رَبّ) and rewrites both codes in
  place (C-5). v2 (user specification 2026-12-23) joins by rule, offers the
  joined and the plain reading side by side, and couples the two words so that
  the matcher can never pair one half of each. Which words carry the article is
  declared in `data/licenses.yaml`.
* **C-29** — the legacy dictionary counts the silent lam before a sun letter
  (دارُالشِّفا as ==--x). The v2 builder drops it, which corrects 584 entries.
* **C-30** — words of one syllable (user specification 2026-12-23): جا, رو, مے,
  طے, اے, ہاں, ماں, پے, ضو are always long (legacy: flexible), کہ, نہ, پہ are long only by
  ishba, and کیا "did" is `-x`. Where two meters fit equally well and are equally
  common, v2 takes the one that shortens fewer final vowels of longer words.
* **C-31** — rulings of the user, 2026-12-23. A word that ends in a consonant y or
  w (مے, پے, طے, نو, ضو, نَے, رَو) is grafted onto a following alif (مے آشام is
  `- = = -`); legacy grafts no word in ے or و. A written shadd and zer (سِرِّ)
  gives `=x`, two licenses. An izafat the printer left out is accepted only inside
  a poem, only one to a line, and only if it brings the line into the meter of
  the lines around it.
* **C-32** — after Pritchett and Khaliq, *Urdu Meter* (user approval 2026-12-24).
  (a) A waw-e-atf after ا is a flexible syllable of its own; after ی, ے or و it
  is either that or turns the vowel into a consonant (سیمابی و is `===x` or
  `==-x`); legacy keeps it apart and short after ا and ی. A consonant y takes it
  like any consonant (نای و, مے و). (b) A sounded he after a long vowel is
  grafted onto a following alif (نگاہ اس). (c) At the end of a line the hamza
  syllable of پائے or پاؤں may be the uncounted short. (d) Id 63 (مضارع مثمن
  اخرب) has a break after its second foot, where an uncounted short may stand;
  the legacy table marks none. (e) Where a line fits both the 30- and the
  32-beat Hindi meter, the 30-beat one wins (`usage: 0` on id -4).
* **C-33** — rulings of the user, 2026-12-24. اے can be short (mir 313: یہ احتیاج
  تجھی تک اے یار لایا ہوں). Offered to every line, that finds wrong meters, so it
  is accepted like an unwritten izafat (C-31): only where a line fits no meter,
  and only to reach the meter of its poem. A classical meter that fits three
  quarters of a poem's scanned lines (`ScoringConfig.poem_regular_share`) leads
  it, even if بحرِ ہندی or بحرِ زمزمہ fits more of them.
* **C-34** — rulings of the user, 2026-12-24, all gated as in C-33: only where a
  line fits no meter, and only to reach the meter of its poem. (a) بہ may be long:
  bah, the stem of بہنا, or Persian "better" (`data/rare_readings.yaml`). As an
  ordinary second reading it gave wrong meters to lines with the preposition.
  (b) In the 30-beat Hindi meter (id -2) a whole foot `==` may be `-=-` (جہاں تہاں),
  never the last, and never so that three shorts meet. A `-=-` across two feet
  is not accepted: with it more than half of all shuffled lines would scan. Also,
  رغم is `=-`, so that علی الرغم is `-==-`; this holds everywhere.
* **C-35** — rulings of the user, 2026-12-24. رو stays long; the short ro of رونا
  is gated as in C-34 (offered to every line it gave four of them a wrong meter).
  جانتا and ٹھانتا are only `=-x`: their noon is a full consonant. The he of آہ is
  carried over to an alif as that of نگاہ is (C-32 b). جیوں is long, or `-x` as
  the plural of جی; this replaces its place among the long words of C-30.
* **C-36** — rulings of the user, 2026-12-24. (a) The gate of C-33 and C-34 also
  opens for a line that fits only a Hindi or zamzama meter. A line that fits a
  classical meter is left as it is, since a poem may change its meter. (b) Where a
  poem fits two classical meters equally well, the one marked `canonical` in
  `data/buhur.yaml` leads; Hindi and zamzama meters take no part. (c) کوئی is `xx`;
  its contraction to one long syllable (koy) is gated.
* **C-37** — ruling of the user, 2026-12-24: a final ن is a sounded noon and never
  stands for ں. Scansion always kept them apart (جان `=-`, جاں `=`); the qafiya
  engine took them for one sound and now reports ikfa (گمان / نہاں). None of the
  510 ghazals of the qafiya set rhymes one with the other.
* **C-38** — written marks. Legacy looks a word up without its marks and lets the
  dictionary decide. In v2 the marks rule readings out (user ruling 2026-12-25): a
  tashdid, a jazm or a ghunna mark (`ن٘`) wins outright; a short vowel puts its reading
  first and keeps the dictionary's behind it. A tashdid one letter off (میّسر) is read
  as the dictionary has it, but only for a word the dictionary knows.
* **C-39** — one letter, one code point: arabic ي ى ك ه ة, decomposed letters,
  presentation forms and tatweel are brought to one form, with their raw spans. A
  half-space inside an unknown word is where the compound is cut (پری‌وش).
* **C-40** — old spellings, rulings of the user, 2026-12-25. For a word the lexicon
  lacks: a bare ے after ا or و is ئے (صداے), with the Urdu reading first after و, for
  the verbs in وے (کہوے); میء and مٔے are مئے; the و of خوا is silent inside a word
  too (غمخواری), unless a jazm shows it is spoken (اِخْوان). For every word a final ء
  after alif is silent when no izafat follows (بناء).
* **C-41** — a line read alone is a poem of one line, so the `canonical` meter of
  C-36 (b) leads there too (2026-12-25). `meter_priors`, if a caller sets any, go before
  it. License penalties stay 0: each was tried at ±0.05 against half the Pritchett
  set and the nusakh Iqbal, and none gained more than 0.12%.
* **C-42** — a line that fits no meter is held against its poem's own first, then the
  nearest others (2026-12-25). It breaks at the fewest neighbouring words, two at most,
  that must change for the line to fit; of equals at the last. A line with more faults
  is blamed syllable by syllable, as before. No line gains or loses a meter by this.
  All equally short places are in `MeterCandidate.breaks`; a line that fits a meter
  other than its poem's has its break from the poem's in `ScanResult.departure`.
* **C-43** — a word with أ that is not on record is looked up with a plain alif (تأثیر
  as تاثیر), however the hamza was typed (2026-12-25).
* **C-44** — Persian forms, ruled by the user 2026-12-25 (`persian.yaml`). Forms of 85
  common verbs are conjugated from their stems (گذشتند, -==-); of two short vowels in a
  row one may fall silent (بشکن, bish-kan). They replace the guess from the spelling.
  کہ and از merge into a word in آ (کآباداں is kaa-baa-daa), but مآل and بآب keep
  theirs. The enclitic ست counts one short. و گر is one word. The last vowel of four
  Arabic words may be heard: اِنَّ, حقُ, رَفَعْنَالَکَ, لَاغَالِبَ. Tried and left out: the
  same for every word, and unmarked homographs of the verbs (نہ, چشم), as both let more
  broken lines pass; and noun endings, which gave 14 words of the corpus a new
  reading, mostly a wrong one.
* **C-45 — words written together (user, 2026-12-25).** The و of خود and خوش is silent also
  inside a longer word that the dictionary does not have (خودگیر `==-`, سرخوش `==`), unless a
  vowel follows (خودی). سرو before برگ, کار, پا, سامان is سر و, `-x`, and no cypress. A word with
  ۃ and an article inside it, and one in لا before an alif, are read by their parts
  (رومۃُالکُبریٰ, لاالٰہ). A word is not cut after a nasal where a half-space parts it already
  (خوں‌گشتہ was read as خوںگ شتہ). Tried and left out: cutting any unknown word at a و, which
  also cut فروختن and پھونکا; and letting any final ن after a long vowel be ں, which lost 8
  lines of the Pritchett set and gave 12 of the corpus another meter.
* **C-46 — کیفیت and its like, and an izafat before و (user, 2026-12-25).** An abstract noun in
  یت has its ye double or single, `==` or `-=`, also where the dictionary has only the
  first (قومیت); a written tashdid leaves only the double one. Not a word like شکایت, nor
  one with a stem of two letters (نیت, اذیت). A zer or ۂ before و is ignored, as no izafat can
  stand there (سبحۂ و زنار). Tried and left out: the same before ہے, and leaving out any one
  izafat, as more broken lines pass; and ہ after a consonant weighing nothing (بند ہو گیا),
  which mended 14 lines, lost 17 of the Pritchett set, and doubled the broken lines that
  pass with a word repeated or inserted.
* **C-47 — words and spellings from Rekhta (user, 2026-12-26).** A plural in وں or یں of a word
  like سڑک loses its second vowel (`=x`); the dictionary kept it (`--x`), which stays as the
  first reading only of a word without Indic letters (ہم نفسوں). The waw before ؤں is short
  (آنسوؤں `=-x`), or long (آرزوؤں), but روؤں is `=x`. An unknown word in ے is read first as its word
  in ہ (مشورے `=-x`), and one in ی as its Persian or Arabic word (خبری `--x`), with the guess
  behind. Inside a compound an alif may take the consonant before it, as between words
  (پرافشاں, C-31), but not that of an article. چاہیئے and چاہئیے are چاہیے; a second ہ only sounds the
  first (شہہ, and بہہ `=`, not the preposition); ۓ is ئے, never an izafat.
* **C-48 — meters from Rekhta (user, 2026-12-26).** Not in legacy: رجز مثمن سالم مضاعف, ہزج مثمن
  اشتر مضاعف, ہزج مثمن محذوف مضاعف (the four-foot line twice), خفیف and رمل مسدس مخبون محذوف مضاعف, متدارک
  مثمن احذّ مضاعف, and بحرِ ہندی of seven فعلن. All have `usage: 0`. Those with a shortened foot
  at mid-line have a break there, each half varies as the single meter does, and the
  cycle of the bahr begins anew after the break. The Hindi one has `only_for_poems`: a
  poem of two lines or more takes it if it fits `poem_regular_share` of them, and more
  than any other meter does. رمل مثمن مخبون may open with فاعلاتن, as id 120 does.
* **C-49 — roots and endings (user, 2026-12-26).** Not in legacy, whose dictionary lists some
  forms of a word and guesses the rest. A form is weighed from its root: an ending in a vowel
  takes the last consonant with it (پیاس =-, پیاسی =x). `Indic` and `Persian` are two
  decomposers of one kind (`scansion/roots.py`), each with its YAML; Arabic goes with Persian.
  A root declared there gives all its forms to the lexicon. Any other word that the dictionary
  lacks is read from its root, by the origin of the root. Both keep the vowel of a closed last
  syllable before وں and یں (کارکنوں), and only a Persian or Arabic one before ی: خبری is `--x`,
  سمجھی `=x`. The Indic one reads participles as their infinitive (جانتے as جاننا, `=-x`).
  Affixes are taken off too (`affixes` in the YAML): نا، بد، بے before a word, دار، مند، دان، گاہ
  and others after it, and ات، انہ، ین، ستان, whose vowel takes the last consonant with it (خطرات
  `--=-`, باغستان `===-`). ب (with, `-`) and بے or بی (without, `=`) go before a word too
  (user, 2026-12-26): بحکم `-=-`, بیدرد `==-`, بیدردوں `==x`. ب and بی only before a Persian or
  Arabic word of three letters that does not begin with alif (بابا, بیان); بسکہ and برقعہ are listed
  as having none. An unknown word gets only the usual reading of its root.
* **C-50 — two layers of affixes, and stems in a vowel (user, 2026-12-27).** Not in legacy.
  An unknown word is taken apart up to two layers deep: بےوفائی is بے, وفا and ئی, `=-=x`. The
  parts of each layer must leave a stem of three letters or more, and the last must be on record.
  `joins` in the YAML are the endings on a stem in a vowel or a silent ہ, whose last syllable
  they change: تمنا + ؤں `-==x`, پردہ + وں `=x`, دیوانہ + گی `==-x`, لڑکی + وں `=-x`. After a word of one
  short syllable and one more the ی closes the first: گلیوں is gal-yoN, `=x`. An affix marked
  `behind` is read better by the spelling rules, so its reading goes after the guess (ہم, خوش, ئی, ئے),
  but ئی and ئے go before it when the word has a prefix as well. `Decomposer.analyses` shows every
  way to take a word apart with every reading; the matcher is given only the usual one (C-49).
  Izafat, atf and wisal between words stay with the licenses.

## 14. Golden seed (12 canonical couplets)

From `tests/canonical_sher_to_bahr_mapping_data.json` (seeded into
`tests/golden/verified.jsonl`). Post-audit state (2026-12-23): entries
`golden|0..15` and `golden|18..23` are `verified`; `golden|16..17` (Kabir
doha) is `legacy_quirk` (13+11 matra doha, not standard classical Urdu
bahr-e-hindi). `golden|1` is labelled per line as maḥdhūf *maqṭūʿ* (id 92);
the table below carries the legacy file's couplet-level label.
`golden|20..21` (which duplicated `golden|4..5`) were replaced with lines 1
and 4 of the classical Ghalib rubāʿī *shab-e zulf-o rukh-e araq-fishān*
(nusakh `diwan-rubaiyat`), bahr confirmed as hazaj musamman akhrab maqbūḍ
abtar.

| # | misra 1 | misra 2 | expected bahr |
|---|---|---|---|
| 0 | دم اندھیرے میں گھٹ رہا ہے خمارؔ | اور چاروں طرف اجالا ہے | خفیف مسدس مخبون محذوف |
| 1 | ہزاروں خواہشیں ایسی کہ ہر خواہش پہ دم نکلے | بہت نکلے مرے ارمان لیکن پھر بھی کم نکلے | ہزج مثمن سالم |
| 2 | رنجش ہی سہی دل ہی دکھانے کے لیے آ | آ پھر سے مجھے چھوڑ کے جانے کے لیے آ | ہزج مثمن اخرب مکفوف محذوف |
| 3 | ہم کو ان سے وفا کی ہے امید | جو نہیں جانتے وفا کیا ہے | خفیف مسدس مخبون محذوف مقطوع |
| 4 | عشق نے غالب نکما کر دیا | ورنہ ہم بھی آدمی تھے کام کے | رمل مسدس محذوف |
| 5 | یہ نہ تھی ہماری قسمت کہ وصالِ یار ہوتا | اگر اور جیتے رہتے یہی انتظار ہوتا | رمل مثمن مشکول |
| 6 | آہ کو چاہیے اک عمر اثر ہونے تک | کون جیتا ہے تری زلف کے سر ہونے تک | رمل مثمن مخبون محذوف مقطوع |
| 7 | دل ہی تو ہے نہ سنگ و خشت درد سے بھر نہ آئے کیوں | روئیں گے ہم ہزار بار کوئی ہمیں ستائے کیوں | رجز مثمن مطوی مخبون |
| 8 | دُکھ میں سَب سُمِرَن کَرے، سُکھ میں کَرے نَ کوئی | جو سُکھ میں سُمِرَن کَرے، دُکھ کاہے کو ہوئے | بحرِ ہندی/ متقارب مسدس مضاعف |
| 9 | انشاؔ جی اٹھو اب کوچ کرو اس شہر میں جی کو لگانا کیا | وحشی کو سکوں سے کیا مطلب جوگی کا نگر میں ٹھکانا کیا | بحرِ زمزمہ/ متدارک مثمن مضاعف |
| 10 | رنجش ہی سہی دل ہی دکھانے کے لیے آ | آ پھر سے مجھے چھوڑ کے جانے کے لیے آ | ہزج مثمن اخرب مکفوف محذوف |
| 11 | پتا پتا بوٹا بوٹا حال ہمارا جانے ہے | جانے نہ جانے گل ہی نہ جانے باغ تو سارا جانے ہے | بحرِ ہندی/ متقارب مثمن مضاعف |

## 15. Aruuz-Core (C) secondary oracle

`Aruuz-Core/AruuzCore/`: `meters_def.c/h` (`NUM_METERS 129`,
`NUM_RUBAI_METERS 12`, `NUM_HINDI_METERS 11`, `NUM_FEET 32`,
`TOTAL_METERS 152`), `tree.c` (binary-tree insert/walk — the ancestor of
CodeTree/PatternTree), `utility.c`, `utf8.c`. Useful for resolving
off-by-ones (C-2) and original foot-parsing semantics.
