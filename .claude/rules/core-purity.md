---
paths:
  - "src/aruuz/core/**"
---

# Core Purity Rules
- Pure Python 3.12+ standard library only. Never import `fastapi`, `fastmcp`, `typer`, `jinja2`, `sqlite3`, or `yaml`.
- All models must be `@dataclass(frozen=True)`, `StrEnum`, or immutable `MappingProxyType` constants.
- Never hardcode scoring weights or word/sher-specific special cases; read all tunables from `ScoringConfig`.
- Keep `CharSpan` offsets indexed strictly into the raw input string.
