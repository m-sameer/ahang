"""An islah arranged for the templates.  Layout only; no prosody."""

from __future__ import annotations

from dataclasses import dataclass

from aruuz.core import Meter

from ..bootstrap import LineReview, Review
from ..serialize import Terms
from .taqti import Piece, Taqti, broken, pieces, raw_word, taqti


@dataclass(frozen=True)
class IslahLine:
    number: int
    text: str
    pieces: tuple[Piece, ...]
    fits: bool
    izafats: tuple[str, ...]  # words that fit only if read with an izafat
    taqti: Taqti | None  # None: the line has no Urdu words


@dataclass(frozen=True)
class IslahView:
    meter: Meter | None
    is_nearest: bool
    is_free: bool
    lines: tuple[IslahLine, ...]


def islah_view(review: Review, terms: Terms) -> IslahView:
    return IslahView(
        review.meter,
        review.is_nearest,
        review.meter is not None and not review.repairable,
        tuple(line_of(number, each, terms) for number, each in enumerate(review.lines, 1)),
    )


def line_of(number: int, each: LineReview, terms: Terms) -> IslahLine:
    line, candidates = each.result.line, each.result.candidates
    first = candidates[0] if candidates else None
    return IslahLine(
        number,
        line.raw,
        pieces(line.raw, broken(line, first)),
        each.fits,
        tuple(raw_word(line.raw, line.words[i]) for i in each.unwritten),
        taqti(line, first, terms) if first else None,
    )
