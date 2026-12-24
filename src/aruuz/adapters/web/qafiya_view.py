"""The qafiya of a poem arranged for the templates.  Layout only."""

from __future__ import annotations

from dataclasses import asdict, dataclass

from aruuz.core import KafiyaResult
from aruuz.core.models import CharSpan

from ..bootstrap import Form, RhymeGroup
from ..rhymes import PoemQafiya
from . import labels
from .taqti import Mark, Piece, pieces


@dataclass(frozen=True)
class FaultView:
    name: str
    meaning: str
    words: str
    lines: tuple[int, int]


@dataclass(frozen=True)
class GroupView:
    lines: tuple[int, ...]  # 1-based
    qafiyas: tuple[str, ...]
    radif: str
    kind: str  # "" if the lines have no qafiya
    meaning: str
    letters: tuple[tuple[str, str], ...]  # name, letter
    faults: tuple[FaultView, ...]
    notes: tuple[tuple[str, tuple[tuple[int, str], ...]], ...]  # what, (line, word)
    advice: tuple[tuple[str, str], ...]  # what is permitted but odd, the words

    @property
    def rawi(self) -> str:
        return dict(self.letters).get(labels.LETTERS["rawi"], "")


@dataclass(frozen=True)
class QafiyaView:
    lines: tuple[tuple[Piece, ...], ...]
    marks: tuple[tuple[Mark, ...], ...]  # by line
    groups: tuple[GroupView, ...]
    single: bool  # one rhyme through the whole poem


def qafiya_view(found: PoemQafiya) -> QafiyaView:
    marked = {
        group.lines[word.line]: _marks(word.span, word.radif_span)
        for group in found.groups
        for word in group.result.words
    }
    marks = tuple(marked.get(i, ()) for i in range(len(found.lines)))
    return QafiyaView(
        lines=tuple(map(pieces, found.lines, marks)),
        marks=marks,
        groups=tuple(_group(g) for g in found.groups),
        single=found.form is Form.GHAZAL,
    )


def _marks(qafiya: CharSpan, radif: CharSpan | None) -> tuple[Mark, ...]:
    if radif is None or radif.start < qafiya.end:  # a respelled word has no exact place
        return ((qafiya, "qafiya"),)
    return (qafiya, "qafiya"), (radif, "radif")


def _group(group: RhymeGroup) -> GroupView:
    result, numbers = group.result, tuple(n + 1 for n in group.lines)
    letters = asdict(result.anatomy) if result.anatomy else {}
    return GroupView(
        lines=numbers,
        qafiyas=result.qafiyas,
        radif=letters.get("radif", ""),
        kind=labels.KINDS[result.kind] if result.kind else "",
        meaning=labels.KINDS_EXPLAINED[result.kind] if result.kind else "",
        letters=tuple((name, letters[k]) for k, name in labels.LETTERS.items() if letters.get(k)),
        faults=tuple(
            FaultView(*labels.FAULTS[f.kind], f.detail, (numbers[f.line_a], numbers[f.line_b]))
            for f in result.faults
        ),
        notes=_notes(result, numbers),
        advice=_advice(result),
    )


def _advice(result: KafiyaResult) -> tuple[tuple[str, str], ...]:
    """What is permitted but worth knowing: its name and the words."""
    parts = (d.partition(": ") for d in result.diagnostics)
    return tuple((labels.ADVICE[name], words) for name, _, words in parts if name in labels.ADVICE)


def _notes(
    result: KafiyaResult, numbers: tuple[int, ...]
) -> tuple[tuple[str, tuple[tuple[int, str], ...]], ...]:
    by_kind: dict[str, list[tuple[int, str]]] = {}
    for note in result.notes:
        by_kind.setdefault(labels.NOTES[note.kind], []).append((numbers[note.line], note.detail))
    return tuple((name, tuple(places)) for name, places in by_kind.items())
