"""SQLite lexicon: build from the legacy schema, read-only lookup, reverse search."""

from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from aruuz.core import Lexicon, legacy_glyph_to_weight
from aruuz.scansion.lexicon import SqliteLexicon, build_lexicon

ROOT = Path(__file__).resolve().parents[2]


def w(code: str) -> tuple[int, ...]:
    return tuple(legacy_glyph_to_weight(c) for c in code)


@pytest.fixture
def source(tmp_path: Path) -> Path:
    path = tmp_path / "legacy.db"
    db = sqlite3.connect(path)
    db.executescript(
        """
        CREATE TABLE mastertable (ID INTEGER, Word TEXT, Muarrab TEXT, Taqti TEXT,
                                  Language TEXT, isVaried BLOB, isPlural BLOB);
        CREATE TABLE exceptions (id INTEGER, Word TEXT, Taqti TEXT, Taqti2 TEXT, Taqti3 TEXT);
        CREATE TABLE plurals (ID INTEGER, Word TEXT, Muarrab TEXT, Taqti TEXT);
        CREATE TABLE variations (ID INTEGER, Word TEXT, Muarrab TEXT, Taqti TEXT, Language TEXT);
        """
    )
    db.executemany(
        "INSERT INTO mastertable VALUES (?,?,?,?,?,?,?)",
        [
            (1, "عمر", "عُمْر  ", "عُمْر", "عربی", b"\x00", b"\x00"),
            (2, "عمر 1", "عُمَر", "عُمَر", "عربی", b"\x00", b"\x00"),
            (3, "نظر", "نَظَر", "نَظَر", "عربی", b"\x01", b"\x01"),
            (4, "اور", "اَور", "اَور", "", b"\x00", b"\x00"),
        ],
    )
    db.executemany(
        "INSERT INTO exceptions VALUES (?,?,?,?,?)",
        [(1, "اور", "=-", "=", None), (2, "بلا", "-x", "=X", ""), (3, "بیدا", "\u0653=x", "", "")],
    )
    db.execute("INSERT INTO plurals VALUES (3, 'نظروں', 'نَظْروں', 'نَظ + روں')")
    db.executemany(
        "INSERT INTO variations VALUES (?,?,?,?,?)",
        [(3, "نجر", "نَجْر", "نَجْر", "")],
    )
    db.commit()
    db.close()
    return path


@pytest.fixture
def lexicon(source: Path, tmp_path: Path) -> SqliteLexicon:
    target = tmp_path / "lexicon.db"
    build_lexicon(source, target)
    return SqliteLexicon(target)


def test_implements_the_port(lexicon: SqliteLexicon) -> None:
    assert isinstance(lexicon, Lexicon)


def test_numbered_homographs_become_one_entry(lexicon: SqliteLexicon) -> None:
    entry = lexicon.lookup("عمر")
    assert entry is not None
    assert entry.readings == (w("=-"), w("-="))
    assert entry.muarrab == "عُمْر"
    assert entry.language == "عربی"


def test_exceptions_override_the_dictionary(lexicon: SqliteLexicon) -> None:
    entry = lexicon.lookup("اور")
    assert entry is not None and entry.readings == (w("=-"), w("="))


def test_typos_in_legacy_codes_are_repaired(lexicon: SqliteLexicon) -> None:
    capital, stray_mark = lexicon.lookup("بلا"), lexicon.lookup("بیدا")
    assert capital is not None and capital.readings == (w("-x"), w("=x"))
    assert stray_mark is not None and stray_mark.readings == (w("=x"),)


def test_varied_words_gain_their_recorded_variations(lexicon: SqliteLexicon) -> None:
    entry = lexicon.lookup("نظر")
    assert entry is not None
    assert entry.readings == (w("-="), w("=-"))
    assert entry.is_varied and entry.is_plural


def test_plurals_and_variations_are_found_by_their_own_spelling(lexicon: SqliteLexicon) -> None:
    assert lexicon.lookup("نظروں") is not None
    assert lexicon.lookup("نجر") is not None


def test_lookup_ignores_diacritics_and_reports_misses(lexicon: SqliteLexicon) -> None:
    assert lexicon.lookup("نَظَرِ") == lexicon.lookup("نظر")
    assert lexicon.lookup("ناموجود") is None
    assert lexicon.lookup("") is None


def test_reverse_weight_query(lexicon: SqliteLexicon) -> None:
    def found(code: str) -> set[str]:
        return {e.surface for e in lexicon.query_by_weights(w(code))}

    assert found("=") == {"اور"}
    assert found("=--=") == set()
    # نظروں is stored as =x: a flexible position matches either weight
    assert found("-=") == {"عمر", "نظر", "بلا"}
    assert found("==") == {"نظروں", "بلا", "بیدا"}
    assert found("x-") == {"عمر", "نظر", "نظروں", "نجر", "اور", "بلا", "بیدا"}


def test_the_database_cannot_be_written(lexicon: SqliteLexicon, tmp_path: Path) -> None:
    with pytest.raises(sqlite3.OperationalError):
        lexicon._db.execute("DELETE FROM words")


def test_missing_database_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        SqliteLexicon(tmp_path / "absent.db")


def test_build_is_deterministic(source: Path, tmp_path: Path) -> None:
    build_lexicon(source, tmp_path / "a.db")
    build_lexicon(source, tmp_path / "b.db")
    assert (tmp_path / "a.db").read_bytes() == (tmp_path / "b.db").read_bytes()


def test_shipped_lexicon() -> None:
    lexicon = SqliteLexicon(ROOT / "data" / "aruuz_nigar.db")
    entry = lexicon.lookup("خواہش")
    assert entry is not None and entry.readings
    assert len(lexicon.query_by_weights(w("=-=="))) > 100


def test_threads_can_share_one_lexicon() -> None:
    lexicon = SqliteLexicon(Path(__file__).resolve().parents[2] / "data" / "aruuz_nigar.db")
    words = ["کو", "عمر", "اثر", "تک", "کون", "زلف", "نقش", "تصویر"]
    expected = [lexicon.lookup(w) for w in words]
    assert None not in expected
    with ThreadPoolExecutor(8) as pool:
        found = list(pool.map(lexicon.lookup, words * 250))
    assert found == expected * 250
