#!/usr/bin/env python3
"""What the legacy engine says about the ghazals of ``tests/golden/qafiya.jsonl``.

Writes ``tests/golden/qafiya_baseline.jsonl``: ``{"key", "pass", "flagged"}`` per
ghazal.  The legacy package is loaded read-only, as in the baseline exporter.

Usage:
    uv run python scripts/export_legacy_qafiya.py
"""

from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

from export_legacy_baseline import PROJECT_ROOT, load_legacy

GOLDEN = PROJECT_ROOT / "tests" / "golden"


def main() -> None:
    sys.dont_write_bytecode = True  # the legacy tree stays as it is
    load_legacy((PROJECT_ROOT.parent / "aruuz-nigar").resolve())
    check = importlib.import_module("aruuz.rhyme.kafiya").check_kafiya
    source = Path(GOLDEN / "qafiya.jsonl").read_text(encoding="utf-8").splitlines()
    passed = 0
    with (GOLDEN / "qafiya_baseline.jsonl").open("w", encoding="utf-8") as file:
        for ghazal in map(json.loads, source):
            # The rhyming lines alone: legacy looks for the radif in every line.
            found = check("\n".join(ghazal["lines"]), has_matla=ghazal["has_matla"])
            flagged = found.get("summary", {}).get("flagged", 0)
            row = {"key": ghazal["key"], "pass": found["pass"], "flagged": flagged}
            file.write(json.dumps(row, ensure_ascii=False) + "\n")
            passed += found["pass"]
    print(f"{passed} of {len(source)} pass")


if __name__ == "__main__":
    main()
