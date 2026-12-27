# data/ — declarative meter and lexicon data

| file | contents |
|---|---|
| `arkan.yaml` | 36 feet: the 32 legacy arkan (8 of them arkan-e-asli) and four line-final overlong feet |
| `zihafat.yaml` | the zihafat, as rewrites from one rukn to another |
| `buhur.yaml` | the buhur and every meter: its feet, the zihafat that derive them, and the legacy ids and names it covers |
| `licenses.yaml` | the licenses the engine applies, with their conditions |
| `qafiya.yaml` | endings, suffixes and same-sound letters for the qafiya engine |
| `islah.yaml` | the repairs islah offers in the CLI, API and MCP tool; its word pairs work only once approved |
| `rare_readings.yaml` | readings tried only to bring a line into the known meter of its poem |
| `aruuz_nigar.db` | read-only SQLite lexicon with precompiled weights, one word to an entry |
| `corrections.yaml` | corrections to the dictionary that wait for review; approved rows go into the lexicon when it is rebuilt |
| `corrections_done.yaml` | the decided ones, approved and rejected; the lexicon is built from them too |
| `indic.yaml` | Indic roots and endings, from which the forms of a word are worked out |
| `persian.yaml` | the same for Persian and Arabic, with the Persian verbs |
| `corruptions.yaml` | corpus lines whose digitized text is wrong, with the line restored |

`corpus/` (not in git) holds the poems of Ghalib and Iqbal for the corpus
pages, from github.com/m-sameer/nusakh (CC0 1.0):
`uv run python scripts/fetch_corpus.py`.

The files above are carried in the package; `corpus/` is not.

**Rule:** meters compile from these files to a deterministic trie at startup.
The `1`/`2` weights are only the compiled runtime representation; the YAML
speaks classical terms (AGENTS.md invariant 5). A foot that its zihafat do not
produce is rejected at load time.

The lexicon is generated; do not edit it by hand:

```sh
uv run python scripts/build_lexicon.py   # reads the legacy database read-only
```
