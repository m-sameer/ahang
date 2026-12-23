# data/ — declarative meter & phonology data (Phase 2)

This directory will hold:

* `arkan.yaml` — the 8 arkan-e-asli + derived arkan (32 in legacy), with
  classical names, mora structure, and legacy cross-reference codes.
* `buhur.yaml` — the 153 meters (130 regular + 12 rubāʿī + 11 special)
  declared in classical terms: base bahr, usul (sabab/watad), and the
  zihafat lineage steps that derive each variant.
* `zihafat.yaml` — the zihafat/ʿilal vocabulary (taskin-e-awsat, rubāʿī
  akhram/akhrab, bahr-e-hindi, bahr-e-zamzama, ḥadaf, rafʿ, kasf, ...).
* `licenses.yaml` — classical licenses (isqat-e-harf, he-e-mukhtafi,
  waw-e-ma'dula, izafat, nun-e-ghunna, ...) with application conditions.
* `aruuz_nigar.db` — read-only SQLite (indexed lexicon + kafiya tables),
  migrated from the legacy database in Phase 2. Replaces
  `kafiya_index.pkl`.

**Rule:** meters compile from these YAML files to a deterministic trie/WFST
at startup. The `1`/`2` weights are only the compiled runtime
representation; the YAML speaks classical terms (see AGENTS.md invariant 5).

Phase 1 ships no YAML yet; the legacy tables in `docs/LEGACY_SPEC.md` are
the source for transcription.
