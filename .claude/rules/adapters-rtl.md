---
paths:
  - "adapters/**"
---

# Adapter & RTL UI Rules
- Adapters are thin shells around `ScansionEngine`, `Lexicon`, and `KafiyaMatcher` protocols — zero prosody logic here.
- FastMCP must call `ScansionEngine` in-process (no local HTTP loopback to FastAPI).
- Web templates must set `dir="rtl"` and `lang="ur"` on poetry containers, use a Nastaliq-capable font stack, and highlight words strictly via `WordToken.span` raw offsets.
