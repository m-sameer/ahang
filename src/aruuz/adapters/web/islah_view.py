"""An islah arranged for the templates.  Layout only; no prosody."""

from __future__ import annotations

from dataclasses import dataclass

from aruuz.core import Meter

from ..bootstrap import RepairKind, Review
from ..serialize import Terms
from . import labels
from .view import LineView, line_view


@dataclass(frozen=True)
class SuggestionView:
    change: str
    is_izafat: bool
    line: LineView


@dataclass(frozen=True)
class IslahLine:
    fits: bool
    line: LineView
    suggestions: tuple[SuggestionView, ...]


@dataclass(frozen=True)
class IslahView:
    meter: Meter | None
    repairable: bool
    lines: tuple[IslahLine, ...]


def islah_view(review: Review, terms: Terms) -> IslahView:
    return IslahView(
        review.meter,
        review.repairable,
        tuple(
            IslahLine(
                each.fits,
                line_view(number, each.result, each.fits, terms),
                tuple(
                    SuggestionView(
                        labels.repair(s.kind, s.before, s.after),
                        s.kind is RepairKind.IZAFAT,
                        line_view(number, s.result, True, terms),
                    )
                    for s in each.suggestions
                ),
            )
            for number, each in enumerate(review.lines, 1)
        ),
    )
