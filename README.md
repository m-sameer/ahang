# aruuz-nigar v2

Clean-sheet, production-grade Python 3.12+ hexagonal library and local server
for classical Perso-Urdu prosody (**ilm-e-aruz**) and rhyme (**ilm-e-qafiya**).

This is a rewrite of the legacy `aruuz-nigar` engine (kept read-only at
`../aruuz-nigar`). The behavioral contract of the legacy engine is frozen in
[`docs/LEGACY_SPEC.md`](docs/LEGACY_SPEC.md).

## Status: Phase 2 (scansion)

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

Later phases add the rhyme engine and thin adapters (FastAPI/HTMX, FastMCP,
Typer). See `AGENTS.md` for the phase plan and invariants.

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
