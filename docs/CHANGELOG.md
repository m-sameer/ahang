# What changed

Newest first. Rules are cited as `C-n`, for `docs/LEGACY_SPEC.md` §13; the reasons
behind each commit are in its message.

## 2026-12-25: the alif of الفِ وصل is not written

In the row ہجے an alif that takes the last letter of the word before is left out, as it is
not heard (user): in پھر اس انداز سے بہار آئی, سن for س ان and را for ر آ. The weights are as
they were.

## 2026-12-25: a taqti by syllable

Every taqti on the site has a row ہجے: the letters of each syllable over its weight
(آ ہ کو چا ہ یے), so that a break shows on the very syllable. `scansion/spoken.py` shares a
word's letters out among the weights the engine gave it; no line scans differently. A
letter that goes to the next word (الفِ وصل) or takes a و is shown where it is heard, and
one with tashdid twice. A word that does not divide clearly is shown whole: 19 of 25,432
in 3,000 lines of the golden set, nearly all of them Arabic with ال (بوالہوس).

A license (رعایت) is now the colour of the syllable it is heard in, not a line under its
word. Isqat, izafat, he-e-mukhtafi, wisal and waw-e-atf have a colour each; a rare one
shares that of its nearest kin, and each is named in a tooltip and for screen readers.

The guide says how to read a taqti row by row, lists those five colours, and has a line of
Ghalib for he-e-mukhtafi beside the other four. The README shows the new taqti; the older
pictures stay in `docs/images/`, as the page of 0.2.0 on PyPI uses them.

## 2026-12-25: what the notes of the reviews had in common

Of the 106 lines with a note or a new answer, 88 scanned already. For the rest (C-46):

* Words like کیفیت (قومیت, غیریت, مدنیت) have their ye double or single.
* A zer or ۂ before و is ignored. Before ہے it is not: one more broken line passed.
* جنیدی is in the dictionary, so that its misplaced tashdid is understood (جُنیّدی).
* 13 more misprints, 76 in all; six of them as the text of Pritchett has the line.
* One more ruling, now 113. All hold.

7 lines gained a meter and none lost one; three left a meter foreign to their poem. Lines
without a meter, even with the poem: 342, before 349. The Pritchett and qafiya figures
are the same. Broken lines that pass: dropped 77, before 78; the rest the same.

## 2026-12-25: words written together, and misprints

The user reviewed 62 more of the lines without a meter
(`docs/reviews/no-bahr-2026-12-25-second.jsonl`).

* **Engine** (C-45): the silent و of خود and خوش inside longer words, سرو that is سر و,
  رومۃُالکُبریٰ and لاالٰہ by their parts, and no cut beside a half-space (خوں‌گشتہ).
* **Dictionary**: باتمیز, بندوبست, سروکار, and خوشیاں, which was guessed wrongly.
* **Text**: 61 misprints with the right text in `data/corruptions.yaml`, 63 in all. Most
  have ن for ں or two words run together. Their pages show the corrected line; the lines
  are still scanned and counted as they stand.
* 15 of the answers joined the rulings, now 112. All hold.
* Left out, with the reasons in C-45: two wider rules, for any joined و and any final ن.

17 lines gained a meter, none lost one and none changed meter. Lines of Ghalib and Iqbal
without a meter, even with the poem: 349 (224 and 125), before 366. The Pritchett and
qafiya figures and the broken lines that pass (78, 10, 8, 87) are the same.

## 2026-12-25: a package, a license and a colophon

* ahang is a package that works without the repository: `import ahang`, `ahang.load()`,
  and the `ahang` command. It carries the dictionary and the rules. The website and the
  MCP server are extras, `ahang[web]` and `ahang[mcp]`.
* The license is GPL-3.0, as the dictionary comes from Aruuz Nigar.
* `server.json` describes the public MCP server for the MCP Registry.
* It is on PyPI: `pip install ahang`.
* A push to `main` runs every check and deploys the site, and a version that does not
  work is taken back at once.
* The site has a colophon (ترقیمہ, `/tarqeema`), and a footer with links to its pages, the
  source on GitHub, and the works it rests on.
* The README is new, with an index of the whole project.

## 2026-12-25: Persian forms, and a guide to the theory

**The engine.** Six lines the user had ruled on were still read otherwise. The user
ruled again on each (C-44), and all 97 rulings now hold.

* `data/persian.yaml` holds 85 Persian verbs. Their persons, tenses, and forms in نَ and
  بِ are worked out by `scansion/persian.py`, and replace the guess from the spelling.
* A word that is also in the dictionary is read as a verb only where its marks say so
  (پَرم). Without marks, نہ and چشم would be read as verbs too, and more broken lines pass.
* ست after a word counts one short. کہ and از merge into a word in آ (کآباداں, زآتش). و گر is
  one word.
* The last vowel is heard in four Arabic words: اِنَّ, حقُ, رَفَعْنَالَکَ, لَاغَالِبَ. As a rule for
  every word, 17 of 471 broken lines passed instead of 11, so it stayed a list.
* Tried and left out: Persian noun endings. They touched 14 words, most of them wrongly.

**The site.** The home page is now a guide to prosody in figures: syllables, sabab and
watad, the eight feet, the ring of related meters, how a meter is named, zihafat, taqti
and its licenses, qafiya, and faults (عیب). Taqti moved from `/` to `/taqti`. The figures
come from the engine and `data/`, and `tests/adapters/test_guide.py` holds them to both.
شتر گربہ and تقابلِ ردیفین are explained there, but the engine does not look for them.

**Figures**, against the version before (`0e0336c`):

| | before | now |
|---|---|---|
| Pritchett set, line alone | 10,209 of 10,498 (97.2%) | the same |
| Pritchett set, whole ghazal | 10,455 of 10,498 (99.6%) | the same |
| Ghalib and Iqbal, line alone, a meter found | 17,774 of 18,218 (97.6%) | 17,784 (97.6%) |
| … in the meter of most of its poem | 17,111 (93.9%) | 17,126 (94.0%) |
| … read with its poem, in that meter | 17,524 (96.2%) | 17,543 (96.3%) |
| Ghalib, no meter even with the poem | 235 of 8,745 | 232 |
| Iqbal, no meter even with the poem | 144 of 9,473 | 134 |
| Qafiya set, ghazals without a false fault | 510 of 510 | the same |
| Rulings that hold | 91 of 97 | 97 |
| Broken lines that pass: dropped, repeated, inserted, swapped | 78, 10, 8, 87 | the same |

14 lines gained a meter and one lost a wrong one (دل تو بیند و اندیشۀ تو می داند). Of 2,658 broken
versions of the lines these rules touch, 94 pass, where 123 did; this was measured
before the last two Arabic words were added. Speed is unchanged, about 0.3 ms a line.

## 2026-12-25: robustness

* Measurement: rulings, damaged lines, other spellings, and a diff over the whole corpus.
* One codepoint for each letter; half-spaces bound compounds; written marks rule readings out.
* The user's rulings on words, old spellings and silent letters. A reading says where it
  came from.
* A line alone takes the canonical meter, and an ambiguous line names its rivals.
* A line that fits nothing is held against its poem's meter, and every place where one
  change would mend it is listed.
* From the review: readings of very long words are bounded, and أ is found under ا (C-43).
