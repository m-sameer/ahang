"""Corrections to the legacy dictionary, reviewed one by one: in ``corrections.yaml``
while they wait, and in ``corrections_done.yaml`` once they are decided."""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Final, Self

from pydantic import BaseModel, ConfigDict, model_validator

from aruuz.core import legacy_glyph_to_weight

from .letters import strip_marks
from .meter_data import MeterDataError, load_yaml
from .spelling import marked_weights
from .syllables import Weights

_KEY: Final = "\ncorrections:"
_ROW: Final = re.compile(r"^\s*- \{word: ([^,}]+)", re.MULTILINE)


class Status(StrEnum):
    PROPOSED = "proposed"  # waits for review and changes nothing
    APPROVED = "approved"
    REJECTED = "rejected"


class Source(BaseModel):
    """Where a proposed reading comes from (``scripts/propose_words.py``)."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    language: str
    lexicon: str
    form: str  # the word as it stands there, with its marks or transliteration


class Correction(BaseModel):
    """Every reading of a word, as marked spellings or, where marks cannot say
    it, as weights (``=`` long, ``-`` short, ``x`` flexible).  With both, the
    marks give the sound and the weights the measure."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    word: str
    marks: tuple[str, ...] = ()
    weights: tuple[str, ...] = ()
    source: Source | None = None
    status: Status

    @model_validator(mode="after")
    def _check(self) -> Self:
        if not self.marks and not self.weights:
            raise ValueError(f"{self.word}: give marks or weights")
        for marked in self.marks:
            if strip_marks(marked) != self.surface:
                raise ValueError(f"{marked} is not {self.word} with marks")
        for code in self.weights:
            if not code or set(code) - set("=-x"):
                raise ValueError(f"{self.word}: bad weights {code!r}")
        return self

    @property
    def surface(self) -> str:
        """The word as the dictionary is asked for it: without marks."""
        return strip_marks(self.word)

    @property
    def readings(self) -> tuple[Weights, ...]:
        codes = (tuple(legacy_glyph_to_weight(g) for g in code) for code in self.weights)
        return tuple(codes) or tuple(marked_weights(m) for m in self.marks)


class _CorrectionsFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    corrections: tuple[Correction, ...]


class _RareReadingsFile(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    readings: tuple[Correction, ...]


def load_rare_readings(path: Path) -> Mapping[str, tuple[Weights, ...]]:
    """Approved readings that are tried only within a known meter, by word."""
    rows = load_yaml(path, _RareReadingsFile).readings
    _refuse_repeats(path, rows)
    return MappingProxyType({r.surface: r.readings for r in rows if r.status is Status.APPROVED})


def load_corrections(*paths: Path) -> tuple[Correction, ...]:
    """The rows of these files; no word may have two."""
    rows = [row for path in paths for row in load_yaml(path, _CorrectionsFile).corrections]
    _refuse_repeats(paths[-1], rows)
    return tuple(rows)


def file_away(waiting: Path, done: Path) -> int:
    """Moves the decided rows, with the comments above them, to the end of ``done``.

    Rows that stand together without an empty line between them move together, once
    all of them are decided.  Returns how many moved."""
    status = {row.surface: row.status for row in load_corrections(waiting, done)}
    before = waiting.read_text(encoding="utf-8"), done.read_text(encoding="utf-8")
    head, _, body = before[0].partition(_KEY)
    kept: list[str] = []
    moved: list[str] = []
    above: list[str] = []  # headings, which go with the rows below them
    count = 0
    for block in filter(str.strip, body.split("\n\n")):
        above.append(block.strip("\n"))
        words = [strip_marks(word) for word in _ROW.findall(block)]
        if not words:
            continue
        decided = all(status[word] is not Status.PROPOSED for word in words)
        (moved if decided else kept).extend(above)
        count += len(words) if decided else 0
        above = []
    kept += above
    if not count:
        return 0
    rest = "\n\n".join(kept)
    waiting.write_text(f"{head}{_KEY}\n{rest}\n" if kept else f"{head}{_KEY} []\n", "utf-8")
    done.write_text(
        before[1].replace(f"{_KEY} []", _KEY).rstrip() + "\n\n" + "\n\n".join(moved) + "\n",
        encoding="utf-8",
    )
    if {row.surface: row.status for row in load_corrections(waiting, done)} != status:
        waiting.write_text(before[0], encoding="utf-8")
        done.write_text(before[1], encoding="utf-8")
        raise MeterDataError(f"{waiting.name}: could not move the decided rows; nothing changed")
    return count


def _refuse_repeats(path: Path, rows: Sequence[Correction]) -> None:
    words = [row.surface for row in rows]
    if len(words) != len(set(words)):
        raise MeterDataError(f"{path.name}: a word is listed twice")
