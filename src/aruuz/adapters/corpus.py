"""The poems of m-sameer/nusakh."""

from __future__ import annotations

import json
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from itertools import groupby
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import yaml
from pydantic import BaseModel, ConfigDict

from .bootstrap import Form

_FORMS = (  # by what genre or section is called; a nazm may rhyme in any way
    ("ghazal", Form.GHAZAL),
    ("qasaid", Form.GHAZAL),
    ("qitaat", Form.GHAZAL),
    ("sehre", Form.GHAZAL),
    ("masnavi", Form.MASNAVI),
    ("rubai", Form.RUBAI),
)

BOOKS = {"ghalib": "کلیاتِ غالبؔ", "iqbal": "کلیاتِ اقبالؔ"}
_GENRES = {
    "ghazaliyat": "غزلیات",
    "qasaid": "قصائد",
    "qitaat": "قطعات",
    "masnavi": "مثنوی",
    "rubaiyat": "رباعیات",
    "sehre": "سہرے",
    "mutafarriqat": "متفرقات",
    "hangami": "ہنگامی کلام",
}


@dataclass(frozen=True)
class Poem:
    id: str
    title: str
    heading: str  # the part of the book it stands in
    lines: tuple[str, ...]
    form: Form | None = None  # None: which lines rhyme is not known
    # Lines known to be misprinted, by number from 1, as the poet wrote them.
    restored: Mapping[int, str] = field(default_factory=dict[int, str])


@dataclass(frozen=True)
class Book:
    slug: str
    title: str
    poems: tuple[Poem, ...]

    def poem(self, poem_id: str) -> Poem | None:
        return next((p for p in self.poems if p.id == poem_id), None)

    def sections(self) -> Iterator[tuple[str, list[Poem]]]:
        """Poems under their headings, in the order of the book."""
        for heading, poems in groupby(self.poems, key=lambda p: p.heading):
            yield heading, list(poems)


@dataclass(frozen=True)
class Corpus:
    books: tuple[Book, ...]

    def book(self, slug: str) -> Book | None:
        return next((b for b in self.books if b.slug == slug), None)


class _Corruption(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    book: str
    poem: str
    text: str
    restored: str
    note: str


class _Corruptions(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    corruptions: tuple[_Corruption, ...]


def load_corpus(folder: Path, corruptions: Path | None = None) -> Corpus:
    """Read whichever books are in ``folder``; none is fine.  ``corruptions``
    lists lines whose text is known to be wrong."""
    known: tuple[_Corruption, ...] = ()
    if corruptions is not None:
        data = yaml.safe_load(corruptions.read_text(encoding="utf-8"))
        known = _Corruptions.model_validate(data).corruptions
    books = []
    for slug, title in BOOKS.items():
        path = folder / f"kulliyat-e-{slug}.jsonl"
        if path.is_file():
            with path.open(encoding="utf-8") as lines:
                rows = [json.loads(line) for line in lines if line.strip()]
            try:
                poems = tuple(_marked(p, slug, known) for p in _poems(rows))
                books.append(Book(slug, title, poems))
            except (KeyError, TypeError) as error:
                raise ValueError(f"{path.name} is not in the expected format: {error!r}") from error
    return Corpus(tuple(books))


def _marked(poem: Poem, book: str, known: Iterable[_Corruption]) -> Poem:
    mine = {c.text: c.restored for c in known if (c.book, c.poem) == (book, poem.id)}
    if not mine:
        return poem
    lines = enumerate(poem.lines, 1)
    return replace(poem, restored={n: mine[text] for n, text in lines if text in mine})


def _poems(rows: Iterable[dict[str, Any]]) -> Iterator[Poem]:
    # Lines outside any poem (a khamsa, stray couplets) go by the source page.
    loose = 0
    for (poem_id, source), group in groupby(rows, key=lambda r: (r["poem_id"], _page(r))):
        lines = list(group)
        first = lines[0]
        title = first["poem_title"] or (first["text"] if poem_id else source)
        if not poem_id:
            loose += 1
            poem_id = f"loose-{loose}"
        form = None if poem_id.startswith("loose-") else _form(first)
        yield Poem(poem_id, title, _heading(first), tuple(r["text"] for r in lines), form)


def _form(row: dict[str, Any]) -> Form | None:
    kind = f"{row['genre'] or ''} {row['section'] or ''}"
    return next((form for name, form in _FORMS if name in kind), None)


def _page(row: dict[str, Any]) -> str:
    """Title of the source page, for rows that have no poem of their own."""
    if row["poem_id"]:
        return ""
    if not row["source"]:
        return row["section_head"]
    return unquote(row["source"]).rsplit("/", 1)[-1].split(".")[0].replace("-", " ")


def _heading(row: dict[str, Any]) -> str:
    diwan, section = row["diwan_head"], row["section_head"]
    if diwan:
        return diwan if diwan == section else f"{diwan}، {section}"
    part = section or unquote(row["source"]).split("/")[0].replace("-", " ")
    genre = _GENRES.get((row["genre"] or "").rsplit("-", 1)[-1])
    return f"{part}، {genre}" if genre else part
