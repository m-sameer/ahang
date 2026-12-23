#!/usr/bin/env python3
"""Compile the legacy word database and ``data/corrections.yaml`` into ``data/aruuz_nigar.db``.

Usage:
    uv run python scripts/build_lexicon.py
    uv run python scripts/build_lexicon.py --source /path/to/legacy.db

The source is opened read-only.  Output is byte-for-byte reproducible.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from aruuz.scansion.lexicon import build_lexicon

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LEGACY_DB = PROJECT_ROOT.parent / "aruuz-nigar" / "aruuz" / "database" / "aruuz_nigar.db"


def main() -> None:
    ap = argparse.ArgumentParser(description="Build the read-only lexicon.")
    ap.add_argument("--source", type=Path, default=LEGACY_DB)
    ap.add_argument("--target", type=Path, default=PROJECT_ROOT / "data" / "aruuz_nigar.db")
    ap.add_argument(
        "--corrections", type=Path, default=PROJECT_ROOT / "data" / "corrections.yaml",
        help="only its approved rows are used",
    )
    args = ap.parse_args()
    if not args.source.is_file():
        raise SystemExit(f"source database not found: {args.source}")
    count = build_lexicon(args.source, args.target, args.corrections)
    print(f"{count} words -> {args.target} ({args.target.stat().st_size / 1e6:.1f} MB)")


if __name__ == "__main__":
    main()
