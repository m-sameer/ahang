<div align="center">

# ahang · آہنگ

**The meter and rhyme of Urdu poetry, worked out and explained.**

[Website](https://ahang.sameer.uber.space) ·
[Guide to prosody](https://ahang.sameer.uber.space/) ·
[Try a verse](https://ahang.sameer.uber.space/taqti) ·
[PyPI](https://pypi.org/project/ahang/) ·
[Changelog](https://github.com/m-sameer/ahang/blob/main/docs/CHANGELOG.md) ·
[Report a mistake](https://github.com/m-sameer/ahang/issues)

[![PyPI](https://img.shields.io/pypi/v/ahang?color=a3268a)](https://pypi.org/project/ahang/)
![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-2a5caa)
![License: GPL-3.0](https://img.shields.io/badge/license-GPL--3.0-1d7a72)
![Meter found: 99.6% of whole ghazals' lines](https://img.shields.io/badge/meter_in_its_ghazal-99.6%25-8a5a00)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="https://raw.githubusercontent.com/m-sameer/ahang/main/docs/images/taqti-dark.png">
  <img src="https://raw.githubusercontent.com/m-sameer/ahang/main/docs/images/taqti-light.png" alt="A couplet of Ghalib scanned: the letters of each syllable over its weight and its foot, with the syllables that use a license in colour" width="820">
</picture>

</div>

Give ahang a line of Urdu verse and it finds the **bahr** (meter), divides the line into
feet (**taqti**), names every license the poet took, and shows where a line breaks. Give it
a ghazal and it finds the **radif** and **qafiya**, the letters of the rhyme, and its
faults. It is a Python library, a command, a website and a server for AI assistants, all
on one engine.

## Contents

- [Install](#install)
- [Use](#use)
  - [Python](#python) · [Command line](#command-line) · [Website](#website) · [JSON API](#json-api) · [MCP server](#mcp-server)
- [How well it works](#how-well-it-works)
- [How it works](#how-it-works)
- [Limits](#limits)
- [Development](#development)
- [Index](#index)
  - [Source](#source) · [Data](#data) · [Documents](#documents) · [Scripts](#scripts) · [Tests](#tests)
- [Credits](#credits)
- [License](#license)

## Install

Python 3.12 or newer. The dictionary and meters are included.

```sh
pip install ahang
```

| Install | What you get |
|---|---|
| `ahang` | the library, and the commands that read verse |
| `ahang[web]` | also `ahang serve`: the website and JSON API on your computer |
| `ahang[mcp]` | also `ahang mcp`: the server for AI assistants |

To try it without installing, with [uv](https://docs.astral.sh/uv/):

```sh
uvx ahang scan "کون جیتا ہے تری زلف کے سر ہونے تک"
```

## Use

### Python

```python
import ahang

engine = ahang.load()

best = engine.scan("کون جیتا ہے تری زلف کے سر ہونے تک").dominant
best.meter.name_urdu   # رمل مثمن مخبون محذوف / مقطوع
best.feet_found        # ('fāʿilātun', 'faʿilātun', 'faʿilātun', 'faʿlun')
best.word_weights      # ((2, 1), (2, 2), (1,), …): 1 is short, 2 is long
best.licenses          # the shortened vowels of ہے and کے

ghazal = ["نقش فریادی ہے کس کی شوخیٔ تحریر کا", "کاغذی ہے پیرہن ہر پیکرِ تصویر کا"]
engine.poem(ghazal).meter.name_urdu               # رمل مثمن محذوف
rhyme = engine.qafiya(ghazal).groups[0].result
rhyme.qafiyas, rhyme.anatomy.rawi                 # ('تحریر', 'تصویر'), 'ر'

for line in engine.qafiya_status(["دل کے پاس", "سب سے خاص"]):
    line.surface, line.status.value, line.sauti_key  # پاس exact_harfi aːs, خاص valid_sauti aːs
```

`dominant` is `None` when no meter fits. `candidates` then holds the nearest ones, each
with the places where the line leaves it. `engine.islah(lines)` holds a draft against its
meter, and `engine.meters()` lists every meter.

### Command line

| Command | What it does |
|---|---|
| `ahang scan LINE` | scans one line |
| `ahang poem FILE` | scans a poem and finds its meter |
| `ahang qafiya FILE` | radif, qafiya and faults; `--form masnavi` or `rubai` for those |
| `ahang islah FILE` | where a draft leaves its meter, with small repairs; `--meter SLUG` names one |
| `ahang meters`, `ahang meter SLUG` | all meters, or one with its derivation |
| `ahang serve` | the website, at http://127.0.0.1:8000 |
| `ahang mcp` | the MCP server; `--http` to serve over HTTP |

Give `-` as `FILE` to read from standard input. The commands that read verse or meters
take `--json`.

### Website

[ahang.sameer.uber.space](https://ahang.sameer.uber.space) is in Urdu, and has a keyboard
for typing it. It draws every line syllable by syllable: the letters as they are heard, over
their weights and feet. A syllable that uses a license is coloured, one colour for each of
the common licenses, and one that leaves the meter is marked.

| Page | |
|---|---|
| [رہنما](https://ahang.sameer.uber.space/) | the theory in pictures, faults of verse included |
| [تقطیع](https://ahang.sameer.uber.space/taqti) | scan a line or a ghazal |
| [قافیہ](https://ahang.sameer.uber.space/qafiya) | check a rhyme |
| [اصلاح](https://ahang.sameer.uber.space/islah) | see a draft over its meter while you type |
| [بحریں](https://ahang.sameer.uber.space/buhur) | every meter and how it is derived |
| [کلام](https://ahang.sameer.uber.space/kalam) | Ghalib and Iqbal, scanned, and [how well the engine does](https://ahang.sameer.uber.space/kalam/tajziya) |
| [طریقہ](https://ahang.sameer.uber.space/tareeqa) | method, sources and limits |
| [ترقیمہ](https://ahang.sameer.uber.space/tarqeema) | colophon |

### JSON API

| Request | Body |
|---|---|
| `POST /api/scan` | `{"line": "…"}` |
| `POST /api/poem` | `{"text": "…"}`, one misra to a line |
| `POST /api/qafiya` | `{"text": "…", "form": "ghazal"}`, or `masnavi`, `rubai` |
| `POST /api/islah` | `{"text": "…", "meter": "SLUG"}`; the meter may be left out |
| `GET /api/meters`, `GET /api/meters/SLUG` | |

```sh
curl https://ahang.sameer.uber.space/api/scan \
  -H 'content-type: application/json' -d '{"line": "دلِ ناداں تجھے ہوا کیا ہے"}'
```

### MCP server

AI assistants can use ahang through the
[Model Context Protocol](https://modelcontextprotocol.io). The public server needs no
sign-in:

```sh
claude mcp add --transport http ahang https://ahang.sameer.uber.space/mcp
```

Or let the assistant run it on your computer, with the command `ahang mcp`. Its tools are
`scan_line`, `scan_poem`, `qafiya_check`, `islah`, `meters_list` and `meter`.

## How well it works

Measured on 2026-12-26. *Pritchett's set* is 10,498 lines of Ghalib and Mir, with the meter
Frances Pritchett gives each ghazal.

| | ahang |
|---|---|
| Pritchett's set, each line alone: right meter | 97.4% |
| Pritchett's set, whole ghazal together | 99.6% |
| Ghalib and Iqbal, 18,218 lines read with their poem: in its meter | 96.7% |
| 510 ghazals of the masters, passed without a false rhyme fault | 510 |
| Lines spoiled on purpose that still pass: word added, repeated, dropped, swapped | 0.6%, 0.8%, 5.9%, 9.1% |
| Time for a line | about 0.4 ms |

Meters were partly tuned on these poets, so expect less on others.
[The live figures](https://ahang.sameer.uber.space/kalam/tajziya) list every line that
fails.

## How it works

1. **Normalize.** One form for each letter, with every word traced back to the text as typed.
2. **Weigh each word** from a dictionary of 89,000 words; by its spelling if it is not there.
3. **Apply the licenses** (isqat, izafat, waw-e-atf, wisal and others) to get every way a word may be read.
4. **Match** all readings at once against the meters, which are derived from the eight
   original feet by their zihafat.
5. **Rank.** The meter that most of the poem fits decides doubtful lines.
6. **Explain.** Feet, licenses, other meters that fit, and the places where one change
   would mend a broken line.

The rules are not in the code but in [`data/`](data), in the terms of classical prosody.
The core has no input or output and no dependencies; the
[architecture](AGENTS.md#architecture-hexagonal) is in `AGENTS.md`.

## Limits

- Write izafats (دلِ ناداں). Without the mark, the engine supplies one in a line at most.
- One or two lines alone may fit several meters. ahang then names them all.
- It judges meter and rhyme, never sense or beauty, and is not made for free verse.
- Hidden ita (ایطائے خفی) is not detected.

## Development

```sh
git clone https://github.com/m-sameer/ahang && cd ahang
uv sync
uv run python scripts/fetch_corpus.py   # once: the poems for the corpus pages
uv run ahang serve
```

Every change must pass:

```sh
uv run ruff check . && uv run pyright && uv run pytest
uv run python scripts/eval_golden.py --engine v2
```

Read [`AGENTS.md`](AGENTS.md) first: it has the rules of the project, what is locked and
what is open. Found a line that is read wrongly? [Open an issue](https://github.com/m-sameer/ahang/issues)
with the line exactly as you typed it and how you read it.

## Index

### Source

| Folder | |
|---|---|
| [`src/ahang`](src/ahang) | the short way in: `ahang.load()` |
| [`src/aruuz/core`](src/aruuz/core) | models, protocols and `ScoringConfig` |
| [`src/aruuz/scansion`](src/aruuz/scansion) | normalizer, word scanner, licenses, matcher, engine |
| [`src/aruuz/rhyme`](src/aruuz/rhyme) | radif, qafiya, its letters and faults |
| [`src/aruuz/islah`](src/aruuz/islah) | a draft against its meter |
| [`src/aruuz/adapters`](src/aruuz/adapters) | command, JSON API, MCP server and [website](src/aruuz/adapters/web) |

### Data

| File | |
|---|---|
| [`arkan.yaml`](data/arkan.yaml), [`zihafat.yaml`](data/zihafat.yaml), [`buhur.yaml`](data/buhur.yaml) | feet, how they change, and the meters |
| [`licenses.yaml`](data/licenses.yaml) | the licenses and their conditions |
| [`indic.yaml`](data/indic.yaml), [`persian.yaml`](data/persian.yaml) | roots, endings and prefixes, by the origin of a word; Persian verbs |
| [`qafiya.yaml`](data/qafiya.yaml), [`islah.yaml`](data/islah.yaml) | rules of rhyme and of repair |
| `aruuz_nigar.db`, [`corrections_done.yaml`](data/corrections_done.yaml), [`rare_readings.yaml`](data/rare_readings.yaml) | the dictionary, corrections to it, and rare readings |
| [`corruptions.yaml`](data/corruptions.yaml) | lines whose digital text is wrong |

More in [`data/README.md`](data/README.md).

### Documents

| Document | |
|---|---|
| [`CHANGELOG.md`](docs/CHANGELOG.md) | what changed, with figures |
| [`AGENTS.md`](AGENTS.md) | rules, architecture, decisions, open work |
| [`LEGACY_SPEC.md`](docs/LEGACY_SPEC.md) | how the earlier engine behaves, and every ruling since (C-1 onward) |
| [`ZIHAF_REVIEW.md`](docs/ZIHAF_REVIEW.md), [`WORDS_TO_REVIEW.md`](docs/WORDS_TO_REVIEW.md), [`reviews/`](docs/reviews) | reviews of zihafat, words and lines |
| [`bugs.yaml`](docs/bugs.yaml) | bugs, and the test that keeps each one fixed |
| [`DEPLOY.md`](docs/DEPLOY.md) | updating the server, and publishing the package |

### Scripts

| Script | |
|---|---|
| [`eval_golden.py`](scripts/eval_golden.py) | accuracy on every test set |
| [`corpus_diff.py`](scripts/corpus_diff.py) | every line a change reads differently |
| [`robustness.py`](scripts/robustness.py), [`rulings.py`](scripts/rulings.py) | spoiled lines, and lines ruled on by hand |
| [`fetch_corpus.py`](scripts/fetch_corpus.py), [`build_lexicon.py`](scripts/build_lexicon.py), [`build_qafiya_set.py`](scripts/build_qafiya_set.py) | get the poems; build the dictionary and the rhyme set |
| [`server_deploy.sh`](scripts/server_deploy.sh) | puts a new version into service, on the server |
| [`export_legacy_baseline.py`](scripts/export_legacy_baseline.py), [`export_legacy_qafiya.py`](scripts/export_legacy_qafiya.py) | record what the earlier engine says |

### Tests

[`tests/`](tests) follows the source. The test sets are in
[`tests/golden`](tests/golden), described in [its README](tests/golden/README.md).

## Credits

- [Aruuz Nigar](https://github.com/tariquesani/aruuz-nigar) by Dr. Tarique Sani: ahang began
  as a rewrite of it, and its dictionary comes from there.
- [Aruuz-Core](https://github.com/sayedzeeshan/Aruuz-Core), the open code of
  [aruuz.com](https://aruuz.com), by Sayed Zeeshan Asghar: a second reference for the rules.
- [Frances W. Pritchett](https://franpritchett.com/): the meters of Ghalib's and Mir's ghazals.
- [nusakh](https://github.com/m-sameer/nusakh): the texts of Ghalib and Iqbal, resting on the
  volunteers of Urdu Mahfil, the [web edition of Ghalib](https://saadatm.github.io/ghalib/)
  and the [Iqbal Cyber Library](https://iqbalcyberlibrary.net/txt/2332.txt).
- [Gulzar](https://github.com/simoncozens/Gulzar), the typeface, and [htmx](https://htmx.org).

## License

[GPL-3.0](LICENSE), as the dictionary comes from Aruuz Nigar, which is under the same
license. The website carries Gulzar (OFL-1.1) and htmx (0BSD); their licenses are beside
them in [`static/vendor`](src/aruuz/adapters/web/static/vendor).
