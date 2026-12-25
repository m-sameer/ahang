#!/usr/bin/env python3
"""Export a legacy-engine baseline for the v2 golden evaluation loop.

Runs the read-only legacy scansion engine over the corpus and writes
``tests/golden/baseline.jsonl`` (one JSON object per misra).

Usage:
    uv run python scripts/export_legacy_baseline.py
    uv run python scripts/export_legacy_baseline.py --resume
    uv run python scripts/export_legacy_baseline.py --corpus ghalib --limit 1000
    uv run python scripts/export_legacy_baseline.py --reuse   # after a change of the corpus

The corpus is the one of ``scripts/fetch_corpus.py``.  ``--reuse`` scans only lines
whose text the present baseline does not have, so the legacy engine must be the one
that made it: commit ef496b0 of aruuz-nigar with its dictionary of 2026-12-23.

The legacy package is loaded from a sibling directory (default:
``../aruuz-nigar``, override with ``--legacy-root`` or the
``ARUUZ_LEGACY_ROOT`` environment variable).  It is pure-stdlib, so no
extra install is required.  For this process the legacy ``aruuz`` package
deliberately shadows the v2 ``aruuz`` package (``sys.path`` ordering);
the script verifies the import actually resolved to the legacy tree.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
import time
from collections.abc import Iterable
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def load_legacy(legacy_root: Path) -> tuple[Any, Any, Any]:
    """Import the legacy engine from ``legacy_root`` (shadows v2 for the
    process) and return ``(Lines, Scansion, error_param)``."""
    if not legacy_root.is_dir():
        sys.exit(f"legacy root not found: {legacy_root}")
    sys.path.insert(0, str(legacy_root))
    aruuz = importlib.import_module("aruuz")
    if not str(getattr(aruuz, "__file__", "")).startswith(str(legacy_root)):
        sys.exit(f"'aruuz' resolved outside the legacy root: {aruuz.__file__}")
    models_mod = importlib.import_module("aruuz.models")
    scansion_pkg = importlib.import_module("aruuz.scansion")
    return models_mod.Lines, scansion_pkg.Scansion, scansion_pkg.Scansion().error_param


def iter_corpus(corpus_dir: Path, which: str) -> Iterable[tuple[str, dict[str, Any]]]:
    files: list[Path] = []
    if which in ("all", "ghalib"):
        files.append(corpus_dir / "kulliyat-e-ghalib.jsonl")
    if which in ("all", "iqbal"):
        files.append(corpus_dir / "kulliyat-e-iqbal.jsonl")
    for path in files:
        if not path.is_file():
            sys.exit(f"corpus file not found: {path}")
        with path.open(encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line:
                    yield path.stem, json.loads(line)


def scan_line(lines_cls: Any, scansion_cls: Any, text: str) -> dict[str, Any]:
    """One fresh engine instance per line (cold timing, no cross-line state)."""
    engine = scansion_cls()
    engine.add_line(lines_cls(text))
    out = engine.get_scansion()
    lr = out["line_results"][0]
    candidates: list[dict[str, Any]] = []
    for r in lr["results"]:
        candidates.append(
            {
                "meter_name": r.get("meter_name", ""),
                "meter_id": r.get("meter_id"),
                "meter_roman": r.get("meter_roman", ""),
                "feet": r.get("feet", ""),
                "meter_pattern": r.get("meter_pattern", ""),
                "full_code": r.get("full_code", ""),
                "is_default": bool(r.get("is_default")),
                "words": [
                    {"w": wc.get("word", ""), "c": wc.get("code", "")}
                    for wc in r.get("word_codes", [])
                ],
            }
        )
    dominant = next((c["meter_name"] for c in candidates if c["is_default"]), None)
    return {"cleaned": lr.get("original_line", ""), "candidates": candidates, "dominant": dominant}


def existing_keys(output: Path) -> set[str]:
    if not output.is_file():
        return set()
    keys: set[str] = set()
    with output.open(encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line:
                keys.add(json.loads(line)["key"])
    return keys


def known_results(output: Path) -> dict[str, tuple[dict[str, Any], float]]:
    """What legacy said of each text in the baseline, and in how many ms."""
    found: dict[str, tuple[dict[str, Any], float]] = {}
    if output.is_file():
        with output.open(encoding="utf-8") as fh:
            for row in map(json.loads, filter(str.strip, fh)):
                said = {k: row[k] for k in ("cleaned", "candidates", "dominant")}
                found[row["raw"]] = said, row["ms"]
    return found


def main() -> None:
    ap = argparse.ArgumentParser(description="Export the legacy-engine baseline.")
    ap.add_argument("--corpus", choices=["all", "ghalib", "iqbal"], default="all")
    ap.add_argument("--limit", type=int, default=0, help="max corpus lines (0 = all)")
    ap.add_argument(
        "--resume", action="store_true", help="skip keys already present in the output"
    )
    ap.add_argument(
        "--reuse", action="store_true", help="keep the results of texts already in the output"
    )
    ap.add_argument("--corpus-dir", default=str(PROJECT_ROOT / "data" / "corpus"))
    ap.add_argument(
        "--legacy-root",
        default=os.getenv("ARUUZ_LEGACY_ROOT")
        or str(PROJECT_ROOT.parent / "aruuz-nigar"),
    )
    ap.add_argument(
        "--output",
        default=str(PROJECT_ROOT / "tests" / "golden" / "baseline.jsonl"),
    )
    args = ap.parse_args()

    legacy_root = Path(args.legacy_root).resolve()
    output = Path(args.output).resolve()
    output.parent.mkdir(parents=True, exist_ok=True)

    lines_cls, scansion_cls, error_param = load_legacy(legacy_root)
    done = existing_keys(output) if args.resume else set()
    known = known_results(output) if args.reuse else {}
    mode = "a" if args.resume else "w"

    n_new = 0
    n_skip = 0
    n_scanned = 0
    t_start = time.perf_counter()

    with output.open(mode, encoding="utf-8") as out_fh:

        def emit(
            key: str, raw: str, result: dict[str, Any], ms: float, source: dict[str, Any]
        ) -> None:
            nonlocal n_new, n_skip
            if key in done:
                n_skip += 1
                return
            rec = {
                "v": 1,
                "key": key,
                "raw": raw,
                "source": source,
                "cleaned": result["cleaned"],
                "candidates": result["candidates"],
                "dominant": result["dominant"],
                "ms": round(ms, 2),
            }
            out_fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
            out_fh.flush()
            n_new += 1
            if n_new % 200 == 0:
                elapsed = time.perf_counter() - t_start
                print(f"  {n_new} new rows, {elapsed / max(n_new, 1):.2f}s/row", flush=True)

        def scan(text: str) -> tuple[dict[str, Any], float]:
            nonlocal n_scanned
            if text in known:
                return known[text]
            n_scanned += 1
            t0 = time.perf_counter()
            result = scan_line(lines_cls, scansion_cls, text)
            return result, (time.perf_counter() - t0) * 1000.0

        # 1) corpus rows
        n_rows = 0
        for corpus_id, rec in iter_corpus(Path(args.corpus_dir), args.corpus):
            text = (rec.get("text") or "").strip()
            if not text:
                continue
            if args.limit and n_rows >= args.limit:
                break
            n_rows += 1
            result, ms = scan(text)
            xml_id = rec.get('xml_id')
            # A row without a stable id gets one by its position, so that every
            # row stays uniquely addressable.
            ident = xml_id if xml_id is not None else f"row-{n_rows}"
            key = f"corpus|{corpus_id}|{ident}|{rec.get('line_n')}"
            source = {
                "corpus_id": corpus_id,
                "xml_id": rec.get("xml_id"),
                "poem_id": rec.get("poem_id"),
                "couplet_id": rec.get("couplet_id"),
                "line_n": rec.get("line_n"),
            }
            emit(key, text, result, ms, source)

        # 2) golden rows (from verified.jsonl, if present)
        verified = PROJECT_ROOT / "tests" / "golden" / "verified.jsonl"
        if verified.is_file():
            for line in verified.read_text(encoding="utf-8").splitlines():
                line = line.strip()
                if not line:
                    continue
                entry = json.loads(line)
                key = str(entry.get("key", ""))
                if not key.startswith("golden|"):
                    continue
                text = (entry.get("raw") or "").strip()
                if not text:
                    continue
                result, ms = scan(text)
                emit(key, text, result, ms, {"kind": "golden", "entry": key})

    elapsed = time.perf_counter() - t_start
    print(
        f"baseline: {n_new} new rows, {n_scanned} scanned, {n_skip} skipped (resume), "
        f"{elapsed:.1f}s total, error_param={error_param} -> {output}",
        flush=True,
    )


if __name__ == "__main__":
    main()
