"""Reading the nusakh files into books and poems."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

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
    assert [sum(len(p.lines) for p in b.poems) for b in books] == [8745, 9473]
    for book in books:
        ids = [p.id for p in book.poems]
        assert len(ids) == len(set(ids))
        assert all(p.title.strip() and p.heading.strip() for p in book.poems)
        headings = [heading for heading, _ in book.sections()]
        assert len(headings) == len(set(headings)), headings


def test_a_known_corruption_is_tied_to_its_line(tmp_path: Path) -> None:
    row = {
        "poem_id": "p", "poem_title": "t", "section": "s", "section_head": "s",
        "diwan_head": None, "genre": None, "source": "a/b.html",
    }
    lines = [KAUN, "خراب مصرع"]
    (tmp_path / "kulliyat-e-iqbal.jsonl").write_text(
        "\n".join(json.dumps(row | {"text": text}) for text in lines), encoding="utf-8"
    )
    notes = tmp_path / "corruptions.yaml"
    notes.write_text(
        "corruptions:\n"
        "  - {book: iqbal, poem: p, text: خراب مصرع, restored: درست مصرع, note: a swap}\n"
        "  - {book: iqbal, poem: p, text: mended upstream, restored: x, note: gone}\n",
        encoding="utf-8",
    )
    [poem] = load_corpus(tmp_path, notes).books[0].poems
    assert poem.lines == tuple(lines)  # the text itself is not touched
    assert poem.restored == {2: "درست مصرع"}


@pytest.mark.skipif(not REAL.is_dir(), reason="run scripts/fetch_corpus.py first")
def test_the_known_corruptions_are_in_the_real_corpus() -> None:
    corpus = load_corpus(REAL, DATA / "corruptions.yaml")
    found = {
        (book.slug, poem.id, poem.lines[n - 1], restored)
        for book in corpus.books
        for poem in book.poems
        for n, restored in poem.restored.items()
    }
    listed = yaml.safe_load((DATA / "corruptions.yaml").read_text(encoding="utf-8"))["corruptions"]
    assert found == {(c["book"], c["poem"], c["text"], c["restored"]) for c in listed}
    assert len(found) == 76
