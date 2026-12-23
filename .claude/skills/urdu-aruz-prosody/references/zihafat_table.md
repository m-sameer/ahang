# Zihafat & meter inventory (generated from the legacy spec)

> Tables in §3–§6 are generated **verbatim** from the legacy
> `aruuz/meters.py` (see `docs/LEGACY_SPEC.md`). They are the behavioral
> ground truth for v2. Notation **verified** (caveat C-4, resolved
> 2026-12-23): standard Perso-Urdu `=` (long/2) / `-` (short/1), LTR
> within each foot; a trailing `-` represents an overlong
> sakin-e-za'id.

## 1. Terminology

* **Zihafat (زحافات)** — licensed modifications of a foot; **ʿilal (علل)**
  — the subset applied to the final foot (ʿarūḍ/ḍarb). In meter *names*,
  the trailing adjectives are the zihafat applied to the base bahr.
* **Usul counts** (feet per *sher*, so halve for one misra): murabbaʿ (4)
  / musaddas (6) / musamman (8); muḍāʿaf doubles the count. The token
  after the bahr name gives it (e.g. `ہزج مثمن` = 8 feet, 4 per misra).
* **Shatr break**: legacy pattern strings use `+` to mark the hemistich
  break (9 regular meters) and `/` between feet.

## 2. Zihafat glossary (classical definitions)

Covers the zihafat named in the legacy meter tables. Letter positions
count written letters of the foot (sākin and mutaḥarrik alike). Every
code below is a foot of the §3 table. Several zihafat act on specific feet;
where a legacy *name* and its pattern disagree, the pattern wins.

| term (adjective) | Urdu | zihaf | effect | feet |
|---|---|---|---|---|
| sālim | سالم | — | unmodified foot | mafāʿīlun `-===` |
| maḥdhūf | محذوف | ḥadhf | final sabab-e-khafīf dropped | mafāʿīlun `-===` → faʿūlun `-==`; fāʿilātun `=-==` → fāʿilun `=-=`; faʿūlun `-==` → faʿal `-=` |
| makhbūn | مخبون | khabn | 2nd letter (sākin) dropped | fāʿilātun `=-==` → faʿilātun `--==`; mustafʿilun `==-=` → mafāʿilun `-=-=`; fāʿilun `=-=` → faʿilun `--=` |
| maṭwī | مطوی | ṭayy | 4th letter (sākin) dropped | mustafʿilun `==-=` → muftaʿilun `=--=`; mafʿūlātu `===-` → fāʿilātu `=-=-` |
| maqbūḍ | مقبوض | qabḍ | 5th letter (sākin) dropped | mafāʿīlun `-===` → mafāʿilun `-=-=`; faʿūlun `-==` → faʿūlu `-=-` |
| makfūf | مکفوف | kaff | 7th letter (sākin) dropped | mafāʿīlun `-===` → mafāʿīlu `-==-`; fāʿilātun `=-==` → fāʿilātu `=-=-` |
| mashkūl | مشکول | shakl | khabn + kaff | fāʿilātun `=-==` → faʿilātu `--=-` |
| maksūf | مکسوف | kasf | final mutaḥarrik (tu) of watad-e-mafrūq dropped; only on mafʿūlātu and its maṭwī/makhbūn forms | mafʿūlātu `===-` → mafʿūlun `===`; with ṭayy → fāʿilun `=-=` |
| maqṭūʿ | مقطوع | qaṭʿ | final watad-e-majmūʿ loses its sākin and the letter before it becomes sākin | mustafʿilun `==-=` → mafʿūlun `===`; fāʿilun `=-=` → faʿlun `==` |
| marfūʿ | مرفوع | rafʿ | opening sabab-e-khafīf dropped (legacy calls this مخلع) | fāʿilun `=-=` → faʿal `-=` |
| aḥadhdh | احذّ | ḥadhadh | final watad-e-majmūʿ dropped | fāʿilun `=-=` → faʿ `=` |
| maqṣūr | مقصور | qaṣr | sākin of the final sabab-e-khafīf dropped, letter before it made sākin (line-final overlong) | mafāʿīlun `-===` → mafāʿīl `-==-`; faʿūlun `-==` → faʿūl `-=-`; fāʿilātun `=-==` → fāʿilāt `=-=-` |
| ahtam | اہتم | hatm | ḥadhf + qaṣr (line-final overlong) | mafāʿīlun `-===` → faʿūl `-=-` |
| azall | ازل | zalal | kharm + hatm (line-final overlong) | mafāʿīlun `-===` → fāʿ `=-` |
| maqṭūf | مقطوف | qaṭf | 5th letter made sākin + ḥadhf | mufāʿalatun `-=--=` → faʿūlun `-==` |
| manḥūr | منحور | naḥr | both opening sababs and the final tu of mafʿūlātu dropped, leaving lā | mafʿūlātu `===-` → faʿ `=` |
| majḥūf | مجحوف | jaḥf | only one sabab of fāʿilātun remains | fāʿilātun `=-==` → faʿ `=` |
| akhram | اخرم | kharm | 1st letter of mafāʿīlun dropped | mafāʿīlun `-===` → mafʿūlun `===` |
| akhrab | اخرب | kharb | kharm + kaff | mafāʿīlun `-===` → mafʿūlu `==-` |
| ashtar | اشتر | shatr | kharm + qabḍ | mafāʿīlun `-===` → fāʿilun `=-=` |
| majbūb | مجبوب | jabb | both final sababs dropped | mafāʿīlun `-===` → faʿal `-=` |
| abtar | ابتر | batr | kharm + jabb (hazaj/rubāʿī) | mafāʿīlun `-===` → faʿ `=` |
| athlam | اثلم | thalm | 1st letter of faʿūlun dropped | faʿūlun `-==` → faʿlun `==` |
| athram | اثرم | tharm | thalm + qabḍ | faʿūlun `-==` → faʿlu `=-` |
| musakkan | مسکن | taskīn-e-awsat | middle of three consecutive mutaḥarrik letters made sākin, so `--` becomes `=` | faʿilātun `--==` → mafʿūlun `===`; faʿilun `--=` → faʿlun `==` |
| muḍāʿaf | مضاعف | — | not a zihaf: the foot sequence is doubled | — |

**Special meter families**: *bahr-e-hindi* (بحرِ ہندی) and *bahr-e-zamzama*
(بحرِ زمزمہ) are not classical buhur; their patterns use placeholder units
`=(=)` / `(=)` and are validated by greedy foot parsing with fixed foot
counts per meter (LEGACY_SPEC §4.3).

## 3. Arkan (32) — legacy table, verbatim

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

## 4. Regular meters (130)

`id` is the legacy index (0..129). `usage` = legacy USAGE flag (1 =
commonly attested). `+` marks the shatr break inside the pattern.
**15 names are duplicated** (see LEGACY_SPEC §4.4) — always use `id`.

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

## 5. Rubāʿī meters (12)

Legacy result id convention: all rubāʿī meters report id `-2`.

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

## 6. Special meters (11) — bahr-e-hindi (8) + bahr-e-zamzama (3)

Legacy result id convention: `-2 - k` for special index `k`.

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

## 7. "Varied" meters (7) — present in the legacy table but NUM_VARIED_METERS = 0 (unused by the matcher)

| idx | bahr (Urdu) | pattern |
|---|---|---|
| 0 | خفیف مسدّس مخبون محذوف مقطوع | `--==/-=-=/==` |
| 1 | خفیف مسدّس مخبون محذوف | `--==/-=-=/--=` |
| 2 | رمل مسدّس مخبون محذوف مقطوع | `--==/--==/==` |
| 3 | رمل مسدّس مخبون محذوف | `--==/--==/--=` |
| 4 | رمل مثمّن مخبون محذوف مقطوع | `--==/--==/--==/==` |
| 5 | رمل مثمّن مخبون محذوف | `--==/--==/--==/--=` |
| 6 | رمل مسدس مخبون | `--==/--==/--==` |
