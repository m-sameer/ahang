"""Download the Ghalib and Iqbal corpora of github.com/m-sameer/nusakh.

The files are CC0 1.0.  They are pinned to one commit and checked against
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

_BASE = (
    "https://raw.githubusercontent.com/m-sameer/nusakh/"
    "296dc1ba55cf7b0cb691826a62f2d5ec773fb407/corpora"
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
        "60ebea4fa673853e434467e914a82252f84e482ca04a68456f85bbbc4cf66a31",
    ),
    Source(
        "kulliyat-e-iqbal.jsonl",
        f"{_BASE}/iqbal/derived/kulliyat-e-iqbal.jsonl",
        "7850a04e07efecd8594def3a4e6955d7ca5d43002de9584d03a53cbdd691d5d6",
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
