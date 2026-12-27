"""SQLite lexicon: build from the legacy schema, read-only lookup, reverse search."""

from __future__ import annotations

import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from aruuz.core import Lexicon, legacy_glyph_to_weight
from aruuz.scansion.corrections import Status, file_away, load_corrections
from aruuz.scansion.lexicon import SqliteLexicon, build_lexicon, word_weights
from aruuz.scansion.meter_data import MeterDataError

ROOT = Path(__file__).resolve().parents[2]
SHIPPED = ROOT / "data" / "aruuz_nigar.db"

DATA = Path(__file__).resolve().parents[2] / "data"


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
            (5, "اہل نظر", "اَہْلِ نَظَر", "اَہ + لے + نَظَر", "", b"\x00", b"\x00"),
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


def test_a_misspelled_syllable_split_gives_way_to_the_marks() -> None:
    # Legacy cut غریبوں as غَربی + بوں and ہنگاموں as ہَن + گزا + موں.
    assert word_weights("غریبوں", "غَرِیبوں", "غَربی + بوں", "") == w("-=x")
    assert word_weights("ہنگاموں", "ہَنْگاموں", "ہَن + گزا + موں", "") == w("==x")
    # Spelled as it sounds, or with a letter doubled, it is not a mistake.
    assert word_weights("انباز", "اَنْباز", "اَم + باز", "فارسی") == w("==-")
    assert word_weights("بچوں", "بَچّوں", "بَچ + چوں", "") == w("=x")


def test_an_empty_entry_is_not_a_word() -> None:
    assert word_weights("بحر", "NF", "NF", "") == ()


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


def test_phrases_are_left_out(lexicon: SqliteLexicon) -> None:
    assert lexicon.lookup("نظر") is not None
    assert lexicon.lookup("اہل نظر") is None


def test_build_is_deterministic(source: Path, tmp_path: Path) -> None:
    build_lexicon(source, tmp_path / "a.db")
    build_lexicon(source, tmp_path / "b.db")
    assert (tmp_path / "a.db").read_bytes() == (tmp_path / "b.db").read_bytes()


def test_shipped_lexicon() -> None:
    lexicon = SqliteLexicon(SHIPPED)
    entry = lexicon.lookup("خواہش")
    assert entry is not None and entry.readings
    assert len(lexicon.query_by_weights(w("=-=="))) > 100


@pytest.mark.parametrize(
    ("words", "code"),
    [
        ("گنوار سنوار سنگار", "-=-"),
        ("سنوارا سنوارے سنواری سنبھلنا", "-=x"),
        ("سنوارنا", "-=-x"),
        ("بھنور کنول سنبھل", "-="),
        ("ہنسی ہنسا پھنسا پھنسی", "-x"),
        ("ہنسنا پھنسنا دھندلا", "=x"),
        ("کنواں کنویں منڈا", "-x"),
        ("انکھڑیاں انکھڑیوں", "=-x"),
        ("سنبھالا", "-=x"),
    ],
)
def test_shipped_words_with_a_medial_ghunna(words: str, code: str) -> None:
    lexicon = SqliteLexicon(SHIPPED)
    for word in words.split():
        entry = lexicon.lookup(word)
        assert entry is not None, word
        assert entry.readings == (w(code),), word


def test_shipped_menh_is_first_of_all_one_long() -> None:
    entry = SqliteLexicon(SHIPPED).lookup("مینہ")
    assert entry is not None
    assert entry.readings[0] == w("=")


def test_shipped_words_with_a_full_noon_have_no_short_opening() -> None:
    lexicon = SqliteLexicon(SHIPPED)
    words = "انوار تنویر عنوان انگار ہنگامہ سنگین انسان منسوب سنبل منبر"
    for word in words.split():
        entry = lexicon.lookup(word)
        assert entry is not None, word
        assert all(r[0] == w("=")[0] for r in entry.readings), word


def test_every_marked_spelling_of_a_homograph_is_kept() -> None:
    lexicon = SqliteLexicon(SHIPPED)
    assert {"دَور", "دُور"} <= set(lexicon.spellings("دور"))
    assert lexicon.spellings("کوئیایسالفظنہیں") == ()


def test_threads_can_share_one_lexicon() -> None:
    lexicon = SqliteLexicon(SHIPPED)
    words = ["کو", "عمر", "اثر", "تک", "کون", "زلف", "نقش", "تصویر"]
    expected = [lexicon.lookup(w) for w in words]
    assert None not in expected
    with ThreadPoolExecutor(8) as pool:
        found = list(pool.map(lexicon.lookup, words * 250))
    assert found == expected * 250


# --- corrections ----------------------------------------------------------------


def _corrected(source: Path, folder: Path, body: str) -> SqliteLexicon:
    path = folder / "corrections.yaml"
    path.write_text(f"corrections:\n{body}", encoding="utf-8")
    build_lexicon(source, folder / "corrected.db", [path])
    return SqliteLexicon(folder / "corrected.db")


def test_only_approved_corrections_replace_an_entry(source: Path, tmp_path: Path) -> None:
    lexicon = _corrected(
        source,
        tmp_path,
        "  - {word: نظر, marks: [نَظْر], status: approved}\n"
        "  - {word: عمر, marks: [عُمَر], status: proposed}\n"
        "  - {word: دانت, weights: ['=-'], status: approved}\n",
    )
    nazar, umr, daant = (lexicon.lookup(x) for x in ("نظر", "عمر", "دانت"))
    assert nazar and nazar.readings == (w("=-"),)
    assert nazar.language == "عربی"  # only the reading is corrected
    assert umr and umr.readings == (w("=-"), w("-="))
    assert daant and daant.readings == (w("=-"),)  # a word legacy did not have


@pytest.mark.parametrize(
    "row",
    [
        "{word: نظر, status: approved}",  # says nothing
        "{word: نظر, marks: [سَفَر], status: approved}",  # another word
        "{word: نظر, weights: ['=?'], status: approved}",
        "{word: نظر, marks: [نَظْر], status: maybe}",
    ],
)
def test_a_faulty_correction_is_refused(source: Path, tmp_path: Path, row: str) -> None:
    with pytest.raises(MeterDataError):
        _corrected(source, tmp_path, f"  - {row}\n")


def test_the_draft_corrections_are_well_formed() -> None:
    decided = load_corrections(DATA / "corrections_done.yaml")
    assert decided and all(c.status is not Status.PROPOSED for c in decided)
    both = load_corrections(DATA / "corrections.yaml", DATA / "corrections_done.yaml")
    assert len(both) >= len(decided)  # and no word stands in both


def test_decided_rows_are_filed_away(tmp_path: Path) -> None:
    waiting, done = tmp_path / "corrections.yaml", tmp_path / "corrections_done.yaml"
    waiting.write_text(
        "# how to review\ncorrections:\n\n  # --- a heading\n\n"
        "  # why\n  - {word: نظر, marks: [نَظْر], status: approved}\n\n"
        "  - {word: عمر, marks: [عُمَر], status: proposed,\n"
        "     source: {language: Urdu, lexicon: x, form: y}}\n\n"
        "  - {word: سفر, weights: ['-='], status: rejected}\n",
        encoding="utf-8",
    )
    done.write_text("# done\ncorrections: []\n", encoding="utf-8")
    before = {c.word: c for c in load_corrections(waiting, done)}
    assert file_away(waiting, done) == 2
    assert [c.word for c in load_corrections(waiting)] == ["عمر"]
    assert [c.word for c in load_corrections(done)] == ["نظر", "سفر"]
    assert {c.word: c for c in load_corrections(waiting, done)} == before
    assert "# why" in done.read_text(encoding="utf-8")
    assert waiting.read_text(encoding="utf-8").startswith("# how to review\n")
    assert file_away(waiting, done) == 0


def test_the_last_row_may_be_filed_away_and_others_follow(tmp_path: Path) -> None:
    waiting, done = tmp_path / "corrections.yaml", tmp_path / "corrections_done.yaml"
    row = "  - {word: %s, weights: ['-='], status: approved}\n"
    done.write_text("# done\ncorrections: []\n", encoding="utf-8")
    for word in ("نظر", "سفر"):
        waiting.write_text("# review\ncorrections:\n" + row % word, encoding="utf-8")
        assert file_away(waiting, done) == 1
        assert load_corrections(waiting) == ()
    assert len(load_corrections(done)) == 2


MARKED = '  - {word: فآناً, weights: ["-=="], status: approved}\n'


def test_a_correction_written_with_marks_is_found(source: Path, tmp_path: Path) -> None:
    entry = _corrected(source, tmp_path, MARKED).lookup("فآناً")
    assert entry and entry.readings == (w("-=="),)


def test_a_word_with_and_without_marks_is_listed_twice(source: Path, tmp_path: Path) -> None:
    with pytest.raises(MeterDataError, match="twice"):
        _corrected(source, tmp_path, MARKED + MARKED.replace("فآناً", "فآنا"))
