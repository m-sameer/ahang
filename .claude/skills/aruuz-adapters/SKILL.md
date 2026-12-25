---
name: aruuz-adapters
description: Rules for the thin adapter layer of ahang — FastAPI + Jinja2/HTMX web app, FastMCP server (stdio or HTTP, in-process), and Typer CLI. Use when adding, changing, or reviewing any endpoint, route, MCP tool, or CLI command. Adapters contain no business logic; they wire composition roots and format output.
---

# aruuz adapters (Phase 3/4)

## Cardinal rule

Adapters are **thin**: request parsing → port calls → response shaping.
Zero business logic, zero metrical knowledge. If an adapter needs a
scansion rule, the rule belongs in the engine behind a port, and the
adapter gets a new port method instead.

## Composition root

Each adapter builds its engine graph once (startup), never per request:

```python
lexicon     = SqliteLexicon(db_path)            # Phase 2
registry    = YamlMeterRegistry(data_dir)       # compiles trie/WFST once
scanner     = WordScannerImpl(lexicon)
matcher     = TrieMeterMatcher(registry)
engine      = ScansionEngineImpl(normalizer, scanner, matcher)
```

Adapters receive `ScansionEngine` (or `KafiyaMatcher`) via constructor
injection; FastAPI apps use `app.state` or a lifespan scope. **No
global singletons**, no module-level `Scansion()` instances (the legacy
web app leaked state across requests — do not copy it).

## FastAPI + Jinja2/HTMX (web)

* Framework deps live in the `web` extra (`[project.optional-dependencies]`).
* Routes are **explicit** (`@app.get("/scan")` etc.) — the legacy
  discovery-based `/api/<path>` router (auto-import of `web/api/*`
  handlers) is forbidden: untestable and a security hazard.
* Templates: Jinja2 + HTMX for interactivity; no SPA build chain.
* Responses: stable JSON envelope for API routes; HTML fragments for HTMX.
* Never serialize a core model by `asdict()` of a mutable object — core
  models are frozen, so `dataclasses.asdict` / `dataclasses.fields`
  serialization is safe and is the canonical way to emit JSON.

### Pages and styles

* Urdu only; no inline style or script (CSP); every page works without JavaScript.
* One notation, `=` and `-`, and one table for every taqti: `web/taqti.py`
  arranges it, `_verse.html` draws it. General pieces are in `_ui.html`.
* `static/css/` is layered: tokens, base, layout, components, verse, figures.
  Colours are written only in `tokens.css`, each as `light-dark(…)`. Tests check
  contrast in both themes and fail on undefined names and unused classes.
* A license is the colour of the syllable it is heard in (`scansion/spoken.py`), named in
  its title and for screen readers; a legend names those in the poem. The common ones have
  a hue each. A new `LicenseKind` needs its colour in `verse.css`.
* A poem's rhyme is shown in the lines of its taqti, never in a second copy. Where
  the form is not known, `ghazal_qafiya` shows it only if the whole rhymes without fault.
* The keyboard, the typing of a Latin keyboard and the map on `/tareeqa` are all
  drawn from `web/keys.py`. Latin letters appear only there, in `<kbd>`.
* The home page is the guide (`web/guide.py`, `guide.html`). Every figure on it is
  checked against the engine or `data/` in `tests/adapters/test_guide.py`.
* A state is a soft tag with words, never colour alone. Check pages in light and
  dark, at phone width too.

## FastMCP (stdio or HTTP, in-process)

* The MCP server runs **in-process** (the engine is in the same Python
  process) — the legacy HTTP-bridge MCP (`mcp/aruuznigar.py` posting to a
  running Flask server) is forbidden: it couples MCP availability to a
  live web server and loses core explainability fields.
* One FastMCP instance, `stdio` by default, HTTP as an opt-in: on 127.0.0.1
  unless `--host` and `--public-host` name a public server.
* MCP tools map 1:1 to port methods: `scan_line`, `scan_poem`,
  `meters_list`, `meter`, `qafiya_check`, `islah`. Each tool returns the full
  `ScanResult`/`KafiyaResult` shape (lineage, licenses, top-K,
  divergences) — MCP clients should get *more* signal, never less.
* Long-running work (corpus scans) is a separate tool with explicit
  `limit`, not hidden in `scan_poem`.

## Typer CLI

* Entry point via `[project.scripts]` (`ahang = "aruuz.adapters.cli:main"`),
  added in Phase 3 (not in Phase 1).
* Subcommands mirror MCP tools; output is plain text or `--json`.
* The CLI is a composition root too: it builds the engine graph and
  calls ports — no direct engine imports.

## Error handling

* Core raises `ValueError` on invalid *data* (bad spans, bad weights).
* Adapters map domain errors to user-facing messages; they never leak
  tracebacks into HTML or MCP text results.
* 4xx for invalid user input, 500 for engine failure — with the
  divergence/lineage payload attached so a 4xx on a meter lookup can show
  *why* (closest meters) instead of a bare "no match".

## What adapters must never do

* import `aruuz.scansion`/`aruuz.rhyme` internals (ports only),
* mutate `NormalizedLine`/`ScanResult` (frozen; copy via `dataclasses.replace`),
* hold per-request engine state in `app.state` beyond the shared graph,
* embed scoring weights (they live in `ScoringConfig`, injected at the
  composition root).
