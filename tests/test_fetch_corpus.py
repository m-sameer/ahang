"""The corpus download only ever accepts the exact pinned files."""

from __future__ import annotations

import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import fetch_corpus
from fetch_corpus import SOURCES, fetch


def test_sources_are_pinned() -> None:
    for source in SOURCES:
        assert "296dc1ba55cf7b0cb691826a62f2d5ec773fb407" in source.url
        assert len(source.sha256) == 64


def test_a_file_with_the_wrong_checksum_is_not_kept(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="checksum"):
        fetch(tmp_path, lambda url: b"something else")
    assert list(tmp_path.iterdir()) == []


def test_good_files_are_written_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    body = b"{}"
    digest = hashlib.sha256(body).hexdigest()
    pinned = tuple(fetch_corpus.Source(s.name, s.url, digest) for s in SOURCES)
    monkeypatch.setattr(fetch_corpus, "SOURCES", pinned)
    calls: list[str] = []

    def download(url: str) -> bytes:
        calls.append(url)
        return body

    fetch(tmp_path, download)
    fetch(tmp_path, download)
    assert len(calls) == len(SOURCES)
