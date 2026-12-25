"""Download the Ghalib and Iqbal corpora of github.com/m-sameer/nusakh.

The files are CC0 1.0.  They are pinned to release 1.1.1 and checked against
their SHA-256, so every checkout works on the same text.  Usage:

    uv run python scripts/fetch_corpus.py [folder]    # default: data/corpus
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from urllib.request import urlopen

_BASE = (  # v1.1.1; the Iqbal of 1.0.0 is defective and was withdrawn
    "https://raw.githubusercontent.com/m-sameer/nusakh/"
    "827b0844e2efd8e6e178953d3d61f9376526185a/corpora"
)


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    sha256: str


SOURCES = (
    Source(
        "kulliyat-e-ghalib.jsonl",
        f"{_BASE}/ghalib/derived/kulliyat-e-ghalib.jsonl",
        "e5493ec4dcb7edc804a020a46ff9d6dce0b13cd0784199dcc757cdb194d71f49",
    ),
    Source(
        "kulliyat-e-iqbal.jsonl",
        f"{_BASE}/iqbal/derived/kulliyat-e-iqbal.jsonl",
        "9982c065b8f1c57e9b81de0f577431994fe91c7ed8d7914d3de390e8319b81da",
    ),
)


def _download(url: str) -> bytes:
    with urlopen(url, timeout=60) as response:  # an https URL from SOURCES
        return response.read()


def fetch(folder: Path, download: Callable[[str], bytes] = _download) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for source in SOURCES:
        target = folder / source.name
        if target.is_file() and _digest(target.read_bytes()) == source.sha256:
            print(f"{target}: already there")
            continue
        body = download(source.url)
        if _digest(body) != source.sha256:
            raise ValueError(f"{source.name}: checksum does not match; nothing written")
        target.write_bytes(body)
        print(f"{target}: {len(body):,} bytes")


def _digest(body: bytes) -> str:
    return hashlib.sha256(body).hexdigest()


def main() -> int:
    default = Path(__file__).resolve().parent.parent / "data" / "corpus"
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("folder", nargs="?", type=Path, default=default)
    try:
        fetch(parser.parse_args().folder)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
