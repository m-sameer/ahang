#!/usr/bin/env python3
"""Block Edit/Write to the locked core contracts and golden data while
.claude/CONTRACT_LOCKED exists."""

import json
import os
import sys
from pathlib import Path

PROTECTED = {
    "src/aruuz/core/models.py",
    "src/aruuz/core/protocols.py",
    "tests/golden/pritchett.jsonl",
    "tests/golden/qafiya.jsonl",
}

project_dir = Path(os.environ.get("CLAUDE_PROJECT_DIR", ".")).resolve()
if not (project_dir / ".claude" / "CONTRACT_LOCKED").exists():
    sys.exit(0)

try:
    payload = json.load(sys.stdin)
except json.JSONDecodeError:
    sys.exit(0)

raw_path = payload.get("tool_input", {}).get("file_path", "")
if not raw_path:
    sys.exit(0)

target = Path(raw_path)
resolved = (target if target.is_absolute() else project_dir / target).resolve()

try:
    rel = resolved.relative_to(project_dir).as_posix()
except ValueError:
    sys.exit(0)

if rel in PROTECTED:
    print(
        f"Blocked: {rel} is contract-locked (see AGENTS.md). "
        "Explain the proposed contract change and wait for explicit approval to unlock.",
        file=sys.stderr,
    )
    sys.exit(2)
