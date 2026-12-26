#!/usr/bin/env python3
"""Compile the legacy word database with the families of ``data/indic.yaml`` and
``data/persian.yaml``, and the corrections, into ``data/aruuz_nigar.db``.

Usage:
    uv run python scripts/build_lexicon.py
    uv run python scripts/build_lexicon.py --tidy    # and file the decided corrections away
    uv run python scripts/build_lexicon.py --source /path/to/legacy.db

The source is opened read-only.  Output is byte-for-byte reproducible.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from aruuz.scansion.corrections import file_away
from aruuz.scansion.lexicon import build_lexicon

PROJECT_ROOT = Path(__file__).resolve().parent.parent
LEGACY_DB = PROJECT_ROOT.parent / "aruuz-nigar" / "aruuz" / "database" / "aruuz_nigar.db"


WAITING = PROJECT_ROOT / "data" / "corrections.yaml"
DONE = PROJECT_ROOT / "data" / "corrections_done.yaml"


def main() -> None:
    ap = argparse.ArgumentParser(description="Build the read-only lexicon.")
    ap.add_argument("--source", type=Path, default=LEGACY_DB)
    ap.add_argument("--target", type=Path, default=PROJECT_ROOT / "data" / "aruuz_nigar.db")
    ap.add_argument(
        "--corrections", type=Path, nargs="+", default=[WAITING, DONE],
        help="only their approved rows are used",
    )
    ap.add_argument(
        "--roots", type=Path, default=PROJECT_ROOT / "data",
        help="folder of indic.yaml and persian.yaml; only their approved families are used",
    )
    ap.add_argument(
        "--tidy", action="store_true",
        help="afterwards move the decided rows of corrections.yaml to corrections_done.yaml",
    )
    args = ap.parse_args()
    if not args.source.is_file():
        raise SystemExit(f"source database not found: {args.source}")
    count = build_lexicon(args.source, args.target, args.corrections, args.roots)
    print(f"{count} words -> {args.target} ({args.target.stat().st_size / 1e6:.1f} MB)")
    if args.tidy:
        print(f"{file_away(WAITING, DONE)} decided rows moved to {DONE.name}")


if __name__ == "__main__":
    main()
