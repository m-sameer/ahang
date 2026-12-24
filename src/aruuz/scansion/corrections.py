"""Corrections to the legacy dictionary, reviewed one by one (``corrections.yaml``)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from enum import StrEnum
from pathlib import Path
from types import MappingProxyType
from typing import Self

from pydantic import BaseModel, ConfigDict, model_validator

from aruuz.core import legacy_glyph_to_weight

from .letters import strip_marks
from .meter_data import MeterDataError, load_yaml
from .spelling import marked_weights
from .syllables import Weights


class Status(StrEnum):
    PROPOSED = "proposed"  # waits for review and changes nothing
    APPROVED = "approved"
    REJECTED = "rejected"


class Correction(BaseModel):
    """Every reading of a word, as marked spellings or, where marks cannot say
    it, as weights (``=`` long, ``-`` short, ``x`` flexible).  With both, the
    marks give the sound and the weights the measure."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    word: str
    marks: tuple[str, ...] = ()
    weights: tuple[str, ...] = ()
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


def load_corrections(path: Path) -> tuple[Correction, ...]:
    corrections = load_yaml(path, _CorrectionsFile).corrections
    _refuse_repeats(path, corrections)
    return corrections


def _refuse_repeats(path: Path, rows: Sequence[Correction]) -> None:
    words = [row.surface for row in rows]
    if len(words) != len(set(words)):
        raise MeterDataError(f"{path.name}: a word is listed twice")
