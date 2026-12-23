---
paths:
  - "data/**"
---

# Declarative Prosody Data Rules
- Express meters and zihafat using canonical Perso-Urdu classical terminology (never opaque weight strings without arkan lineage).
- Every meter requires a unique ASCII `slug`; never key priors or lookups by Urdu display name.
- Validate all YAML meter files against the Pydantic schema on load; fail fast on duplicate slugs or invalid weights.
