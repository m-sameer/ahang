"""Lexicon port over a read-only SQLite file, and the builder for that file.

The legacy database stores syllabified spellings; the builder compiles them
to weights once, so a lookup at run time is a single indexed read.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from threading import Lock
from typing import Final

from aruuz.core import WEIGHT_FLEX, WEIGHT_LONG, WEIGHT_SHORT, LexiconEntry, legacy_glyph_to_weight

from .corrections import Status, load_corrections
from .indic import load_indic
from .letters import ALIF, ALIF_MADD, strip_marks, strip_weightless, with_plain_alif
from .persian import load_persian
from .roots import family_forms
from .spelling import has_silent_lam, marked_weights
from .syllables import Weights, parse_letters, weigh_dictionary_word

_PLURALS: Final = ("وں", "یں")
_WAW_PLURAL: Final = "وؤں"
_LONG_FINAL: Final[Weights] = (WEIGHT_LONG, WEIGHT_FLEX)
_KEPT_VOWEL: Final[Weights] = (WEIGHT_SHORT, WEIGHT_SHORT, WEIGHT_FLEX)
_INDIC: Final = frozenset("ٹڈڑھ")
_EMPTY: Final = "NF"  # legacy's mark for "not found"
_SOUND_ONLY: Final = frozenset("اآویےہۂۃةؤئءعنم")

_SCHEMA = """
CREATE TABLE words (
    id INTEGER PRIMARY KEY,
    surface TEXT NOT NULL UNIQUE,
    muarrab TEXT NOT NULL,
    language TEXT NOT NULL,
    is_plural INTEGER NOT NULL,
    is_varied INTEGER NOT NULL
);
CREATE TABLE readings (
    word_id INTEGER NOT NULL REFERENCES words (id),
    rank INTEGER NOT NULL,
    weights TEXT NOT NULL,
    PRIMARY KEY (word_id, rank)
) WITHOUT ROWID;
CREATE TABLE spellings (
    word_id INTEGER NOT NULL REFERENCES words (id),
    rank INTEGER NOT NULL,
    muarrab TEXT NOT NULL,
    PRIMARY KEY (word_id, rank)
) WITHOUT ROWID;
CREATE INDEX readings_by_weights ON readings (weights, word_id);
"""


class SqliteLexicon:
    """Read-only lookups; safe to share, holds no per-request state."""

    def __init__(self, path: Path) -> None:
        if not path.is_file():
            raise FileNotFoundError(f"lexicon not found: {path} (run scripts/build_lexicon.py)")
        uri = f"{path.resolve().as_uri()}?mode=ro&immutable=1"
        self._db = sqlite3.connect(uri, uri=True, check_same_thread=False)
        # Threads that run the same cached statement at once corrupt each
        # other's rows, so a query is executed and read under this lock.
        self._lock = Lock()
        patterns = self._db.execute("SELECT DISTINCT weights FROM readings")
        self._patterns = tuple(p for (p,) in patterns)

    def lookup(self, surface: str) -> LexiconEntry | None:
        bare = strip_marks(surface)
        # As written first: a few words are on record with أ.
        for form in dict.fromkeys((bare, with_plain_alif(bare))):
            if (entry := next(self._fetch("w.surface = ?", (form,)), None)) is not None:
                return entry
        return None

    def query_by_weights(self, weights: Sequence[int]) -> tuple[LexiconEntry, ...]:
        wanted = [p for p in self._patterns if _compatible(_decode(p), weights)]
        marks = ",".join("?" * len(wanted))
        where = f"w.id IN (SELECT word_id FROM readings WHERE weights IN ({marks}))"
        return tuple(self._fetch(where, wanted))

    def spellings(self, surface: str) -> tuple[str, ...]:
        """Every marked spelling on record; homographs have several (دَور, دُور)."""
        query = (
            "SELECT s.muarrab FROM spellings s JOIN words w ON w.id = s.word_id"
            " WHERE w.surface = ? ORDER BY s.rank"
        )
        bare = strip_marks(surface)
        for form in dict.fromkeys((bare, with_plain_alif(bare))):
            with self._lock:
                rows = self._db.execute(query, (form,)).fetchall()
            if rows:
                return tuple(marked for (marked,) in rows)
        return ()

    def _fetch(self, where: str, args: Sequence[str]) -> Iterator[LexiconEntry]:
        query = (
            "SELECT w.surface, w.muarrab, w.language, w.is_plural, w.is_varied,"
            " (SELECT group_concat(weights) FROM"
            "   (SELECT weights FROM readings WHERE word_id = w.id ORDER BY rank))"
            f" FROM words w WHERE {where} ORDER BY w.id"
        )
        with self._lock:
            rows = self._db.execute(query, args).fetchall()
        for surface, muarrab, language, plural, varied, readings in rows:
            yield LexiconEntry(
                surface=surface,
                muarrab=muarrab,
                readings=tuple(_decode(r) for r in readings.split(",")),
                language=language,
                is_plural=bool(plural),
                is_varied=bool(varied),
            )


def _encode(weights: Weights) -> str:
    return "".join(map(str, weights))


def _decode(text: str) -> Weights:
    return tuple(map(int, text))


def _compatible(a: Sequence[int], b: Sequence[int]) -> bool:
    return len(a) == len(b) and all(
        x == y or WEIGHT_FLEX in (x, y) for x, y in zip(a, b, strict=True)
    )


# ---------------------------------------------------------------------------
# Building
# ---------------------------------------------------------------------------


@dataclass
class _Draft:
    muarrab: str = ""
    language: str = ""
    is_plural: bool = False
    is_varied: bool = False
    readings: dict[Weights, None] = field(default_factory=dict)  # ordered set
    spellings: dict[str, None] = field(default_factory=dict)  # ordered set

    def add(self, readings: Iterable[Weights]) -> None:
        self.readings.update(dict.fromkeys(r for r in readings if r))


def build_lexicon(
    source: Path, target: Path, corrections: Sequence[Path] = (), roots: Path | None = None
) -> int:
    """Compile the legacy database at ``source`` into ``target``.

    Precedence follows the legacy lookup: exceptions, then the main table
    (with its numbered homographs and recorded variations), then plurals,
    then variations.  The forms of the families that ``indic.yaml`` and
    ``persian.yaml`` in the folder ``roots`` declare, and then the approved corrections,
    replace the readings of a word.  Phrases are left out: the engine asks for one word
    at a time.
    Returns the number of words written.
    """
    legacy = sqlite3.connect(f"{source.resolve().as_uri()}?mode=ro", uri=True)
    try:
        drafts = _read_legacy(legacy)
    finally:
        legacy.close()
    for rules in (load_indic(roots), load_persian(roots)) if roots else ():
        for surface, readings in family_forms(rules).items():
            drafts.setdefault(surface, _Draft()).readings = dict.fromkeys(readings)
    for fix in load_corrections(*corrections) if corrections else ():
        if fix.status is Status.APPROVED:
            draft = drafts.setdefault(fix.surface, _Draft())
            draft.muarrab = fix.marks[0] if fix.marks else ""
            draft.readings = dict.fromkeys(fix.readings)
            draft.spellings = dict.fromkeys(fix.marks)

    target.unlink(missing_ok=True)
    db = sqlite3.connect(target)
    try:
        db.executescript(_SCHEMA)
        for ident, surface in enumerate(sorted(drafts), 1):
            d = drafts[surface]
            db.execute(
                "INSERT INTO words VALUES (?,?,?,?,?,?)",
                (ident, surface, d.muarrab, d.language, d.is_plural, d.is_varied),
            )
            db.executemany(
                "INSERT INTO readings VALUES (?,?,?)",
                [(ident, rank, _encode(r)) for rank, r in enumerate(d.readings)],
            )
            db.executemany(
                "INSERT INTO spellings VALUES (?,?,?)",
                [(ident, rank, s) for rank, s in enumerate(d.spellings)],
            )
        db.commit()
        db.execute("VACUUM")
    finally:
        db.close()
    return len(drafts)


def _read_legacy(db: sqlite3.Connection) -> dict[str, _Draft]:
    main: dict[str, _Draft] = {}
    plurals: dict[str, _Draft] = {}
    variations: dict[str, _Draft] = {}
    varied_ids: dict[int, _Draft] = {}

    def collect(
        table: dict[str, _Draft], word: str, muarrab: str, taqti: str, language: str
    ) -> _Draft:
        surface = strip_marks(re.sub(r"\s+\d+$", "", word)).strip()
        draft = table.setdefault(surface, _Draft())
        draft.muarrab = draft.muarrab or (muarrab or "").strip()
        marked = (muarrab or "").strip()
        if strip_marks(marked) == surface != marked:
            draft.spellings[marked] = None
        draft.language = draft.language or (language or "").strip()
        draft.add([word_weights(surface, muarrab or "", taqti or "", (language or "").strip())])
        return draft

    columns = "ID, Word, Muarrab, Taqti"
    for ident, *row, varied, plural in db.execute(
        f"SELECT {columns}, Language, isVaried, isPlural FROM mastertable ORDER BY ID"
    ):
        draft = collect(main, *row)
        draft.is_plural |= plural == b"\x01"
        if varied == b"\x01":
            draft.is_varied = True
            varied_ids[ident] = draft
    for _, *row in db.execute(f"SELECT {columns}, '' FROM plurals ORDER BY ID, Word"):
        collect(plurals, *row).is_plural = True
    for ident, *row in db.execute(f"SELECT {columns}, Language FROM variations ORDER BY ID, Word"):
        weights = collect(variations, *row).readings
        if ident in varied_ids:
            varied_ids[ident].add(weights)

    exceptions: dict[str, _Draft] = {}
    for word, *codes in db.execute(
        "SELECT Word, Taqti, Taqti2, Taqti3 FROM exceptions ORDER BY id"
    ):
        draft = exceptions.setdefault(strip_marks(word).strip(), _Draft())
        draft.add(_from_glyphs(c) for c in codes if c)
        if (known := main.get(strip_marks(word).strip())) is not None:
            draft.muarrab, draft.language = known.muarrab, known.language
            draft.spellings = known.spellings

    for surface, draft in main.items():
        _add_final_alif_reading(surface, draft)
    merged = {**variations, **plurals, **main, **exceptions}
    for surface, draft in merged.items():
        _correct_plural(surface, draft)
    return {s: d for s, d in merged.items() if s and d.readings and len(s.split()) == 1}


def word_weights(surface: str, muarrab: str, taqti: str, language: str) -> Weights:
    """Weights of a legacy entry; none if legacy only noted that it has none."""
    if _EMPTY in (muarrab.strip(), taqti.strip()):
        return ()
    # The syllables on record count the silent lam of دارُالشِّفا.
    differ = has_silent_lam(muarrab) or _consonants(muarrab) != _consonants(taqti)
    if muarrab.strip() and differ:
        return marked_weights(muarrab)
    return weigh_dictionary_word(surface, taqti, language)


def _consonants(text: str) -> str:
    """The letters that the two spellings of an entry must share.

    Legacy writes syllables as they sound, so vowels, hamza, ain and nasals
    differ, and a closing consonant is often repeated.
    """
    bare = strip_weightless(strip_marks(text))
    letters = "".join(c for c in bare if c.isalpha())
    single = "".join(c for c, before in zip(letters, " " + letters, strict=False) if c != before)
    return "".join(c for c in single if c not in _SOUND_ONLY)


def _from_glyphs(code: str) -> Weights:
    # two hand-typed rows carry a capital X and a stray combining madd
    glyphs = (g for g in code.lower() if not g.isspace() and not unicodedata.combining(g))
    return tuple(legacy_glyph_to_weight(g) for g in glyphs)


def _add_final_alif_reading(surface: str, draft: _Draft) -> None:
    """Three-letter words in alif can always be read short-long (آ: long-long)."""
    letters = [c for c, _ in parse_letters(surface)]
    if len(letters) != 3 or letters[-1] != ALIF:
        return
    opening = WEIGHT_LONG if letters[0] == ALIF_MADD else WEIGHT_SHORT
    first = next(iter(draft.readings), ())
    if first not in ((opening, WEIGHT_LONG), (opening, WEIGHT_FLEX)):
        draft.add([(opening, WEIGHT_LONG)])


def _correct_plural(surface: str, draft: _Draft) -> None:
    """The dictionary has plurals with every vowel of the singular.

    سَڑَک loses the second one, saR-koN; a Persian or Arabic word may keep it, as in
    ہم نفسوں.  The waw of آنسو is short before ؤں, and seldom long (آرزوؤں).  A verb
    like روؤں has no other syllable before its waw, and stays as it is.
    """
    found: dict[Weights, None] = {}
    for weights in draft.readings:
        if surface.endswith(_WAW_PLURAL) and len(weights) > 2 and weights[-2:] == _LONG_FINAL:
            found[(*weights[:-2], WEIGHT_SHORT, WEIGHT_FLEX)] = None
        if surface.endswith(_PLURALS) and weights == _KEPT_VOWEL:
            if _INDIC.isdisjoint(surface):
                found[weights] = None
            found[_LONG_FINAL] = None
        else:
            found[weights] = None
    draft.readings = found
