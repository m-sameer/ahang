# data/ — declarative meter and lexicon data

| file | contents |
|---|---|
| `arkan.yaml` | 34 feet: the 32 legacy arkan (8 of them arkan-e-asli) and the two overlong rubāʿī endings |
| `zihafat.yaml` | the zihafat, as rewrites from one rukn to another |
| `buhur.yaml` | the buhur and every meter: its feet, the zihafat that derive them, and the legacy ids and names it covers |
| `licenses.yaml` | the licenses the engine applies, with their conditions |
| `aruuz_nigar.db` | read-only SQLite lexicon with precompiled weights |

**Rule:** meters compile from these files to a deterministic trie at startup.
The `1`/`2` weights are only the compiled runtime representation; the YAML
speaks classical terms (AGENTS.md invariant 5). A foot that its zihafat do not
produce is rejected at load time.

The lexicon is generated; do not edit it by hand:

```sh
uv run python scripts/build_lexicon.py   # reads the legacy database read-only
```
