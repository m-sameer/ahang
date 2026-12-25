# ahang

Clean-sheet, production-grade Python 3.12+ hexagonal library and local server
for classical Perso-Urdu prosody (**ilm-e-aruz**) and rhyme (**ilm-e-qafiya**).

This is a rewrite of the legacy `aruuz-nigar` engine (kept read-only at
`../aruuz-nigar`). The behavioral contract of the legacy engine is frozen in
[`docs/LEGACY_SPEC.md`](docs/LEGACY_SPEC.md).

## Status: all five phases done and deployed; Phase 5 (islah) signed off 2026-12-24

- `src/aruuz/core/` — frozen models, protocols, `ScoringConfig` (locked)
- `docs/LEGACY_SPEC.md` — full legacy behavior spec
- `scripts/export_legacy_baseline.py` → `tests/golden/baseline.jsonl`
- `scripts/eval_golden.py` — golden evaluation loop
- `.claude/skills/` — project skills (prosody domain, eval loop, conventions)

- `data/` — meters, feet, zihafat and licenses in YAML, and the read-only
  lexicon `aruuz_nigar.db` (built by `scripts/build_lexicon.py`)
- `src/aruuz/scansion/` — normalizer, word scanner, licenses, trie matcher and
  engine; `build_stack(data_dir)` in `compose.py` wires them

```python
from pathlib import Path
from aruuz.core import ScoringConfig
from aruuz.scansion.compose import build_stack

engine = build_stack(Path("data")).engine
result = engine.scan("کون جیتا ہے تری زلف کے سر ہونے تک", ScoringConfig())
print(result.dominant.meter.name_urdu)
```

- `src/aruuz/rhyme/` — radif, qafiya words, harf-e-rawi and the letters around
  it, faults (ita, shaygan, sinad, iqwa, ikfa, ghulu) and notes; its endings,
  thresholds and same-sound letters are in `data/qafiya.yaml`
- `src/aruuz/islah/` — a poet's draft held against its meter. The page `/islah`
  shows the weights of each line over those of the meter, checks a line again as it
  is edited, and suggests nothing. The CLI, API and MCP tool also offer small
  repairs (another form of a word, an izafat, a small word dropped), checked for
  meter, never for sense; their word lists are in `data/islah.yaml`
- `src/aruuz/adapters/` — the `ahang` command, a JSON API, the Urdu web pages and
  the MCP server

```sh
uv run python scripts/fetch_corpus.py   # once: Ghalib and Iqbal, for the corpus pages
uv run ahang serve                      # http://127.0.0.1:8000; docs/DEPLOY.md for a public server
uv run ahang scan "کون جیتا ہے تری زلف کے سر ہونے تک"
uv run ahang poem ghazal.txt --json
uv run ahang qafiya ghazal.txt          # --form masnavi or rubai for those
uv run ahang islah ghazal.txt           # --meter SLUG to name the meter meant
```

MCP server for AI assistants, running the engines in its own process:

```sh
uv run ahang mcp                        # stdio
uv run ahang mcp --http --port 8001     # http://127.0.0.1:8001/mcp; docs/DEPLOY.md for a public server
```

Tools: `scan_line`, `scan_poem`, `qafiya_check`, `islah`, `meters_list`, `meter`.

JSON API: `POST /api/scan {"line"}`, `POST /api/poem {"text"}`,
`POST /api/qafiya {"text", "form"}`, `POST /api/islah {"text", "meter"}`,
`GET /api/meters`, `GET /api/meters/{slug}`.

The pages follow the reader's light or dark setting. Colours, sizes and spaces are
named once, in `static/css/tokens.css`. The home page is a guide to the theory in
figures drawn from the engine; taqti is at `/taqti`; `/tareeqa` tells readers how results are
found, from which sources, and with what limits. An Urdu keyboard opens beside every
field; its layout is in `src/aruuz/adapters/web/keys.py` and is mapped on `/tareeqa`.

The pages ship HTMX (0BSD) and the Gulzar font (OFL); both licenses are in
`src/aruuz/adapters/web/static/vendor/`.

See [`docs/CHANGELOG.md`](docs/CHANGELOG.md) for what changed, `AGENTS.md` for the phase plan, invariants and open work,
[`docs/DEPLOY.md`](docs/DEPLOY.md) for updating the server, and
[`docs/bugs.yaml`](docs/bugs.yaml) for reporting a bug.

## Getting started

```sh
uv sync
uv run pytest
uv run ruff check .
uv run pyright
uv run python scripts/eval_golden.py
```

## Golden evaluation loop

```sh
# 1. Export legacy-engine baseline over the corpus (~1 hour, backgroundable)
uv run python scripts/export_legacy_baseline.py

# 2. Hand-audit tests/golden/verified.jsonl (flip status to "verified")

# 3. Evaluate
uv run python scripts/eval_golden.py               # legacy baseline
uv run python scripts/eval_golden.py --engine v2   # v2, with legacy beside it
```
