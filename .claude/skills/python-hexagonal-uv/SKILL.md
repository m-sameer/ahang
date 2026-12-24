---
name: python-hexagonal-uv
description: Repository conventions for ahang — uv tooling (sync/run/lock), src layout, hexagonal boundaries, core-purity rules (no framework/IO imports), frozen-dataclass contracts, and the ruff/pyright/pytest gate configuration. Use when adding code to src/ or scripts/, touching pyproject.toml, or setting up the environment.
---

# Python hexagonal + uv conventions (ahang)

## Tooling

* **uv** is the only environment manager. `uv sync` creates `.venv` and
  installs the project (editable) + the `dev` group (pytest, ruff,
  pyright).
* Run everything through `uv run ...` (never bare `python`).
* Gates — every milestone must pass all four:

```sh
uv run ruff check .
uv run pyright
uv run pytest
uv run python scripts/eval_golden.py
```

* Lint/type/test config lives in `pyproject.toml` (`[tool.ruff]`,
  `[tool.pyright]`, `[tool.pytest.ini_options]`). Ruff: py312 target,
  line-length 100, rules E/F/W/I/UP/B/SIM/C4/RUF. Pyright: standard
  mode, `include = ["src", "scripts", "tests"]`, `extraPaths = ["src"]`.

## Layout

```
src/aruuz/          the importable package (src layout; hatchling build)
  core/             PURE: frozen models, Protocols, ScoringConfig
  scansion/         Phase 2 engine (implements core ports)
  rhyme/            Phase 4 engine (same NormalizedLine tokens + phonology)
  islah/            Phase 5 repairs for lines that leave their meter
  adapters/         Phase 3/4 thin shells (FastAPI, FastMCP, Typer)
data/               declarative YAML + read-only SQLite (Phase 2)
scripts/            operational tooling (baseline export, eval)
tests/              pytest + tests/golden/ (JSONL, excluded from ruff)
docs/               LEGACY_SPEC.md (behavioral contract of the legacy)
.claude/skills/     project skills (always keep in sync with reality)
```

## Core purity (enforced by tests/test_smoke.py)

`src/aruuz/core/` must import **only** the standard library. The test
walks the package's source and fails on forbidden imports: fastapi,
fastmcp, typer, jinja2, sqlite3, yaml, os, sys, socket, pickle, requests.
If you find yourself wanting one of these in core, you are in the wrong
layer: the port belongs in `core/protocols.py`, the implementation in the
engine or an adapter.

## Contract discipline

* Core models are `@dataclass(frozen=True)`. No `__setattr__` tricks, no
  `object.__setattr__`, no mutable default fields (use `field(default_factory=...)`
  returning `MappingProxyType`).
* `CharSpan` always indexes the **raw** RTL input line.
* All tunables live in `ScoringConfig` — a new magic number in the matcher
  is a contract violation (AGENTS.md invariant 2).
* `models.py` / `protocols.py` are locked (see AGENTS.md "Contract lock"):
  changes need a lock-table row + user sign-off.

## Adding an engine (Phase 2+)

1. Implement the port (`MeterMatcher`, `WordScanner`, ...) in
   `src/aruuz/<engine>/` as a class — no module-level singletons.
2. Dependencies (lexicon, meter registry, config) are constructor
   arguments; construction happens in an adapter or a composition root,
   never inside the engine.
3. Add unit tests that construct the engine with fakes (ports are
   runtime-checkable Protocols — fakes are plain classes).
4. Parity gate: `uv run python scripts/eval_golden.py` must not regress
   `verified` entries.

## Scripts

* Scripts are operational, not library code: `argparse`, incremental
  output, `--resume` where runs are long.
* The legacy engine is loaded dynamically (`importlib` + `sys.path` insert
  of the sibling `../aruuz-nigar`); that legacy `aruuz` package must
  shadow the v2 one for the process — the exporter asserts this.
* Scripts may use `cast(Any, ...)` around the dynamic legacy import so
  pyright stays clean; do not import legacy modules statically.
