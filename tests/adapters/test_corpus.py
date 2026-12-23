"""Reading the nusakh files into books and poems."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aruuz.adapters.corpus import load_corpus

from .conftest import DATA, KAUN

REAL = DATA / "corpus"


def test_a_loose_line_without_a_source_goes_by_its_section(tmp_path: Path) -> None:
    row = {
        "poem_id": None,
        "poem_title": None,
        "section": "zarb-e-kalim",
        "section_head": "ضربِ کلیم",
        "diwan_head": "ضربِ کلیم",
        "genre": None,
        "text": KAUN,
        "source": None,
    }
    path = tmp_path / "kulliyat-e-iqbal.jsonl"
    path.write_text(json.dumps(row), encoding="utf-8")
    [poem] = load_corpus(tmp_path).books[0].poems
    assert poem.title == poem.heading == "ضربِ کلیم"


def test_a_broken_file_is_reported_as_such(tmp_path: Path) -> None:
    (tmp_path / "kulliyat-e-iqbal.jsonl").write_text('{"text": "x"}', encoding="utf-8")
    with pytest.raises(ValueError, match=r"kulliyat-e-iqbal\.jsonl"):
        load_corpus(tmp_path)


@pytest.mark.skipif(not REAL.is_dir(), reason="run scripts/fetch_corpus.py first")
def test_the_real_corpus_is_read_whole() -> None:
    books = load_corpus(REAL).books
    assert [sum(len(p.lines) for p in b.poems) for b in books] == [8745, 9469]
    for book in books:
        ids = [p.id for p in book.poems]
        assert len(ids) == len(set(ids))
        assert all(p.title.strip() and p.heading.strip() for p in book.poems)
        headings = [heading for heading, _ in book.sections()]
        assert len(headings) == len(set(headings)), headings
