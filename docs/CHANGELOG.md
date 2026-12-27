# What changed

Newest first. Rules are cited as `C-n`, for `docs/LEGACY_SPEC.md` §13; the reasons
behind each commit are in its message.

## 2026-12-27: the lexicon without its phrases

* The legacy dictionary has 47,709 phrases (آئین نو) among its 89,126 entries. The engine asks for one word at a time,
  so none was ever found. `build_lexicon` now leaves them out: 41,417 entries, and 4.7 MB in place of 12.0.
  The other entries are the same, and none of 28,716 lines is read differently.
* Looked at and kept: 5,640 words that the rules for roots and endings would weigh just as the dictionary does. 4,731
  of them have marks, which rhyme and marked text need, and as entries they are sure, not guessed.

## 2026-12-27: the tent and the circles in the guide

* «خیمے کی زبان»: the words of prosody that come from the tent and the journey, in four drawn steps: the tent, the
  couplet as a tent, a foot as peg and ropes, and the camel. The meanings were read in al-Muhkam and Lisan al-Arab;
  where they give more than one origin (عروض, روی) the page says so.
* «خلیل کے دائرے» takes the place of the two rings: a strip that is read from three places, the strip bent
  into a circle, and all five circles with a bahr or «مہمل» for every start (`web/dawair.py`). The reasons for their
  names are from Thanawi's Kashshaf. Tests hold each start against `data/buhur.yaml`: 19 of its 20 bahrs
  stand in the circles, all but jamil.
* The drawings are SVG in the page, in the colours of the theme, without script.
* «ماخذ اور مطالعہ» (`web/sources.py`): 26 numbered sources, each cited where it is used, and five books to read
  next. A source is listed only for what was read in it. Two claims changed on the way: who added متدارک is disputed
  (al-Akhfash or al-Jawhari), and جدید، قریب and مشاکل are rare in Persian too.
* Without a source yet, and the page says so: shaygan, ghulu, shikast-e-narwa, and the two faults of expression.
* The colophon says that more books are being digitised in tashih to test the engine on, and links to its form for
  volunteers.

## 0.3.0 (2026-12-27)

What is new since 0.2.0; the entries below, down to "a taqti by syllable", say more.

* **Rhyme, line by line.** `engine.qafiya_status(lines, form, policy)` says for each rhyming line whether it
  rhymes by its letters, by sound only, with a fault or not at all, with a key of its sounds. New names in
  `ahang`: `LineQafiya`, `QafiyaStatus`, `QafiyaPolicy`, `MismatchKind`.
* **Fewer false faults.** پیوند, کنول, بھنور, طرف, فرہنگ and the like are no longer called sinad.
* **More words weighed.** Words are read from their roots, endings and prefixes; readings were added from Wiktionary, from
  reviews and from the meter itself.
* **Taqti by syllable** on the site, with its licenses in colour.

Nothing was taken out of the public API. Some lines get another meter or other weights than in 0.2.0.

## 2026-12-27: the qafiya by letter and by sound

`ahang.load().qafiya_status(lines, form, policy)` gives every rhyming line one status, its letters and a
key of its sounds (`rhyme/sauti.py`). It is for checking scans, where ص for س may be a misread letter.

* `exact_harfi`: by the same letters; `valid_sauti`: by the same sounds in other letters (خاص / پاس,
  پردہ / آیا); `prosodic_defect`: ikfa, iqwa, sinad, ita, shaygan or ghulu, by the names they have here;
  `hard_mismatch`: no rhyme, or no radif. The line named is the one that differs from most.
* `strict_harfi` makes a rhyme by sound a mismatch of kind `orthographic`; `allow_sauti` is the
  default. The other kinds of mismatch are `radif_missing`, `ghunna` (ن for ں) and `no_rhyme`.
* The key has one sign for س ث ص, for ز ذ ض ظ, for ت ط and for ہ ح. A silent ہ is aː and a sounded one h.
  ق and ک, dentals and retroflexes, ن and ں stay apart. A capital is a vowel not on record.
* Another rawi is ikfa only if the pair is in `near_sound` of `qafiya.yaml` (user, 2026-12-27): voiced and
  not, said near by, dental and retroflex, aspirated and not. Any other is a mismatch. Letters of
  one sound are never ikfa here. The analysis of poems still calls every other rawi ikfa.
* False sinad, also in the analysis of poems: a waw or ye before the rawi is no longer taken for a long vowel
  where the weight of the word speaks against it (کنول, بھنور, بوالہوس) or the word is not on record (اطول). It may
  then be either, and is a fault only if neither rhymes. Of dictionary words with such a weight and with vowels
  on record it is a consonant in 1,319 and a vowel in 75, so it is allowed and not forced. A way to say a
  word that is on record without its vowels counts too (طرف), and a weight and a spelling that differ
  by the last short syllable only are of one word (پیوند, فرہنگ).
* Of 9,092 rhyming lines of Ghalib, Iqbal and Wali (1927), sinad falls from 27 to 11 and no line is newly at fault.
  رین is said ra-yan too, as Wali rhymes it (user). Left as they are: اوست with دوست, and words said otherwise than on record.
* On the 3,765 qafiyas of Ghalib and Mir: no defect and no mismatch. Of 29 with the
  last letter swapped for one of its sound, all are named: 27 as `valid_sauti`, and 2 as a defect, as the
  misspelt word is not in the dictionary.

The locked contract is as before.

## 2026-12-27: weights inferred from the meter

`scripts/infer_weights.py`, offline: where a poem's meter is sure and every word of a line but one is
known, the meter says what that word weighs. The word is given each weight in turn and the matcher is
asked whether the line fits, so izafat, wisal, atf and the extra final short follow the engine's own rules.
Words that are sure join a staging lexicon, and the lines are read again. It takes JSONL and
TEI. No reading changes by it: `--write` adds `proposed` rows to `corrections.yaml`.

* A meter is locked by the lines without an unknown word, over 60% of which must keep to it.
  Meters of free count are left out, and the same line in two editions counts once.
* A weight is sure (`high`) if three lines leave the word no other, its letters allow it, and at most
  5% of its lines gainsay it. Those are listed; some are misprints with an izafat left out (گل زار چمن).
* `--check` hides words of the dictionary and infers them: 904 of 904 `high` ones are right, where the
  spelling rules are for 817; of `medium` 1,253 of 1,267, and 1,088.
* On Ghalib and Iqbal, 1,958 words are only guessed, in 7,369 places. 396 are now sure, which leaves 2,057
  places. The guess was right already for 388 of them; it is wrong for بینش, دگرگوں, سکندری, شہنشاہی,
  چمنستاں, کردنی, شبنمستاں and فلسطیں.
* The Pritchett set is not read unless named, as the engine is measured on it.

The eight words were approved by the user (2026-12-27) and are in `corrections_done.yaml`. Of 28,716 lines, 1
gained a meter, 3 changed to their poem's, 1 changed its meter alone, 1 has other weights, and none lost its meter.

## 2026-12-27: words in two layers, and endings on a vowel

An unknown word is taken apart up to two layers deep (user; C-50): بےوفائی is `=-=x`, where it
was read only as `-==x`, and شرابخانوں is شراب, خانہ and وں. New are the endings on a word in a vowel or a silent
ہ (`joins` in `indic.yaml` and `persian.yaml`): تمناؤں, دعائیں, پردوں, دیوانگی, بندگاں, لڑکیوں; and the affixes ہم, خوش
and ناکی. `Decomposer.analyses` shows every way to take a word apart, with every reading.

* Over the dictionary's own words, each hidden in turn, the first reading is right for 33,882 of 41,245,
  before 33,600; 361 are mended and 79 spoiled.
* Left out, as the spelling rules read them better: با, لا, کم, کر, the plural in اں, and یں in
  place of ا. ہم, خوش, ئی and ئے go behind the guess.
* The matcher is still given only the usual reading of the stem, as decided on 2026-12-26.
* نصیبی is `-=x` in the dictionary, no longer `==` (user), so خوشنصیبی is `=-=x`. By it alone one line
  of Iqbal gained its meter, and two with کم نصیبی got their poem's.

Of 28,716 lines, 3 gained a meter, 5 changed to their poem's, 9 have other weights, and none lost
its meter. The Pritchett and qafiya sets, the rulings and the broken lines are as before.

## 2026-12-26: ب for with, بے and بی for without

These are prefixes now (user; C-49), so words with them need no row: بخون, بیدرد and بیوفا are out of
the corrections, and so are the proposals بحکم and بچرخ. Five lines changed, all for the
better: one gained its meter (بوقتِ سرنگونی), two got their poem's (بدہن, بسجودے), and two are weighed
right (بوداع, بدہن). None was lost, and as many broken lines pass as before.

## 2026-12-26: the decided corrections in a file of their own

`corrections.yaml` holds only the rows that wait for review. The decided ones are in
`corrections_done.yaml`, from which the lexicon is built as well.
`scripts/build_lexicon.py --tidy` rebuilds it and moves the rows decided since.

The user has reviewed the readings from Wiktionary, and they are in the lexicon. Nine of them
cost 17 lines their meter and were changed with the user's consent (خزان, سکو, گذرا, بہر, حالیا, شہنشاہ,
بھنا, افشاندہ, افشاند). Three more would have broken 27 lines: حکم as `-=`
is rejected, گوار is `-=-` and کرس `-=`. No row waits for review. البتہ is `==x`, as a line
of Jaun Eliya needs its end long. Since before the review 5 lines gained a meter, 10 changed theirs with their poem,
and none was lost. Pritchett set: line alone 10,223, before 10,221; whole ghazal 10,457, as before.

## 2026-12-26: affixes, and readings proposed from Wiktionary

* **سنورا** and its like are `=x`, and `--x` as well (user): `may_keep_vowel` in `indic.yaml`. The line
  of Jaan Nisar Akhtar that had lost its meter has it again.
* **Affixes** (C-49). Each was counted over the dictionary's own words, and is in the YAML only
  if it is right more often than the spelling rules. Together they are right for 1,396 of
  1,526 words, and the rules for 1,092. Left out for being worse: با, بر, ان, نو, پر, پا, ور, and the plural
  in ان. Two lines gained their meter, one changed to its poem's, and none was lost.
* **`scripts/propose_words.py`**, offline: it looks up the words of the corpora that are only
  guessed in the Wiktionary extracts of kaikki.org (Urdu, Hindi, Persian, Arabic) and adds
  `proposed` rows with their `source` to `corrections.yaml`. It shows them unless told to
  `--write`, and never touches a word that has a row. `--check` compares it with the
  dictionary: Urdu agrees on 92.7% of the words that both have,
  Persian on 91.4%, Hindi on 89.8% and Arabic on 88.0%.
* Of 2,874 guessed words it found 701: 619 guesses were right, and 82 rows wait for review.
* Tried and left out: every reading of the root for an unknown word. Two lines gained a
  wrong meter, and one more line with swapped words passed. A root with an optional
  tashdid is declared, or has rows, as امیدیں and امیدوں.

## 2026-12-26: rulings on the roots, and the corpus of Rekhta

* **Rulings of the user:** سمرقند is `-==-`, so سمرقندی is read right; امیدوں has both readings;
  سنورا and its like are `--x` (`keeps_vowel` in `indic.yaml`); ہزج مثمن محذوف مضاعف is the four-foot
  line twice.
* **Rows no longer needed** in `corrections.yaml`: تأسف and تأمل, which the dictionary has by itself.
  The other rows that read the same without it hold vowel marks, or are parts of other
  words (الحاجات). Tried and left out: taking 3,948 words that the root patterns read the same out of the
  compiled dictionary. 17 lines turned wrong, 8 more lost their meter, and more
  broken lines passed, as izafat, compounds and ال are read from words on record.
* **Measured on Rekhta**, the poems of github.com/amir9ume/urdu_ghazals_rekhta (1,314 poems,
  21,068 lines; not kept here), against the last commit: 1,110 lines without a meter,
  before 1,292; 19,028 in the commonest meter of their poem, before 18,783.
  It showed two faults of the entry below, now mended: the second ہ of گہہ may
  stand for an izafat (جلوہ گہہ ناز), and کرامات is no compound of ات.
* One line lost its meter there, مرے خلوت کدے کے رات دن یوں ہی نہیں سنورے, which needs سنورے
  as `=x` (mended in the entry above). The four-foot line twice stays, by the user, though a ghazal of Javed Akhtar (ذرا موسم تو بدلا ہے) fits seven مفاعیلن and a فعولن in 13 of 14
  lines, and the four-foot line twice in 6.

The other corpora: three of Iqbal's lines with سمرقند now have their meter, and no line lost
its own.

## 2026-12-26: a word read from its root

Two decomposers of one kind (user; C-49), `Indic` and `Persian`: each is a class over the
same `scansion/roots.py`, with the same keys in `indic.yaml` and `persian.yaml`.

* **Declared roots.** One row for پیاس gives پیاسا, پیاسے, پیاسی and پیاسوں to the lexicon. Seven
  Indic roots (پیاس, پیار, مہنگ, اٹھ, رکھ, لکھ, سنور) and one Persian (پیال) take the place of 28 rows
  of `corrections.yaml`. A row there still goes before a form from a root: پیاسا and پیاری keep
  the one reading the user approved. New by this are سنورا and its like, مہنگوں as `=x`, and a
  second reading of پیالا.
* **Unknown words** are read from a root in the dictionary, by its origin: جانتے as جاننا, نگہبانی
  from نگہبان. Over the dictionary's own words this is right for 95.6% of Indic forms, where the
  spelling rules are for 89.9%, and for 95.6% of Persian and Arabic ones, against 83.1%. The
  guess stays behind it.
* The rows of `corrections.yaml` that the user approved are in the lexicon; امیدوں was
  approved after them.
* Tried and left out: every reading of the root for an unknown word (one more line with
  swapped words passed, by ناامیدی as `===x`); the root in place of the guess (more broken
  lines passed); an Indic root in a closed syllable before ا, ے and ی, where the guess is better.
* سنواریں no longer names a nun-e-ghunna license, as it is now read from سنوار.

Of 28,716 lines, 4 gained a meter, one of Mir's was mended, and none was lost or turned wrong.
Four changed meter with their poem: three to the poem's own, and the سمرقندی line from one
wrong meter to another. Ghalib and Iqbal without a meter, even with the poem: 332, before 336.
Pritchett set: line alone 10,221 of 10,498, before 10,209; whole ghazal 10,457, before 10,456.
Broken lines that pass: 78 with a word dropped, before 77, by the approved rows and not by the
decomposers, and within the record; the other kinds as before.

## 2026-12-26: what kept lines of Rekhta from scanning

The user listed the causes, with examples, from a corpus of Rekhta that is not in this
repository (254 misras by words, 85 by meters, 68 by spelling). What is here was made
from the examples, and measured on the corpus in the entry above.

* **Words** (C-47). 16 rows in `data/corrections.yaml`: تھکن, بہلا, دھنک, نگراں, انگڑائی, مہنگائی,
  بندھ, سنورتی, and the second reading of امیدیں, اٹھیں, رکھوں, پیالے. 21 more, other
  forms of the same words (لکھوں, مہنگا, پیالی), were `proposed`; the user approved all but امیدوں. By rule: the plurals سڑکوں and
  آنسوؤں, مشورے as مشورہ, خبری as خبر, and the alif of پرافشاں.
* **Meters** (C-48). Seven new ones, and رمل مثمن مخبون may open with فاعلاتن. The Hindi one of
  seven فعلن is offered to poems only: offered to every line it took
  some of Mir's from the longer Hindi meters, and claimed lines that have no meter.
* **Spelling** (C-47): چاہیئے, شہہ, and ۓ as ئے. مۓ was read as مے with an izafat.
* Tried and left out: reading any verb form from its stem (سنور + تی), which over the
  dictionary was wrong 115 times where the guess was right, and right 99 times where it was
  wrong; مضموں as a form of مضمہ, which lost more than a dozen lines; and the ہ form in place of the guess
  rather than before it, which lost two of Mir's.
* Known: a line of دوہرا ہزج اشتر may have an uncounted short at its middle, but not at the
  quarters, where the single meter allows one.

Of 28,716 lines, 7 gained a meter, 10 changed from a foreign meter to their poem's, 17 have
other weights, and none lost its meter. Ghalib and Iqbal without a meter, even with the
poem: 336, before 342. One line of Ghalib (کیونکر اس بت سے رکھوں جان عزیز, in both texts) is taken
for khafif when read alone, and is right in its ghazal. Pritchett set, whole ghazal:
10,456 of 10,498, before 10,455; line alone the same, 10,209. The rulings and the qafiya
set hold, and as many broken lines pass as before.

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
