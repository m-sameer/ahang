"""The small changes a line can take, whether or not they mend its meter.

They work on the line as the poet typed it: only the words that change are
touched, and signs around them stay.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import pairwise
from typing import Final

from aruuz.core import Lexicon
from aruuz.scansion.letters import strip_marks

from .data import IslahData

ZER: Final = "\u0650"
_HAMZA: Final = "\u0654"
_WAW: Final = "و"
_HE: Final = "ہ"
_LONG_VOWELS: Final = frozenset("اآویے")
_NOT_PERSIAN: Final = frozenset("ٹڈڑھے")


class RepairKind(StrEnum):
    """In the order they are offered: the least change to the sense first."""

    FORM = "form"  # another form of the same word (یہاں, یاں)
    IZAFAT = "izafat"  # an izafat written or taken away
    DROP = "drop"  # a small word taken out
    MOVE = "move"  # words put in another place


@dataclass(frozen=True)
class Repair:
    """``before`` became ``after``.  A word that is dropped leaves ``after``
    empty; for one that moves it is the word it now follows, empty at the start."""

    kind: RepairKind
    text: str
    before: str
    after: str
    size: int = 0  # how far words moved


@dataclass(frozen=True)
class _Piece:
    """A word as typed, with the signs around it."""

    lead: str
    word: str
    trail: str

    @property
    def text(self) -> str:
        return f"{self.lead}{self.word}{self.trail}"

    @property
    def bare(self) -> str:
        return strip_marks(self.word)

    @property
    def izafat(self) -> bool:
        return self.word.endswith((ZER, _HAMZA, "ۂ", "ۀ"))


def _pieces(line: str) -> list[_Piece]:
    found: list[_Piece] = []
    for chunk in line.split():
        kept = [i for i, c in enumerate(chunk) if unicodedata.category(c)[0] in "LM"]
        if not kept:  # a lone sign goes with the word before it
            if found:
                last = found.pop()
                found.append(_Piece(last.lead, last.word, f"{last.trail} {chunk}"))
            continue
        a, b = kept[0], kept[-1] + 1
        found.append(_Piece(chunk[:a], chunk[a:b], chunk[b:]))
    return found


def _join(pieces: Sequence[_Piece]) -> str:
    return " ".join(p.text for p in pieces)


def repairs(line: str, lexicon: Lexicon, data: IslahData) -> Iterator[Repair]:
    """Every single change.  The last word carries the rhyme and never changes."""
    pieces = _pieces(re.sub(r"\s+", " ", line.strip()))
    if not 1 < len(pieces) <= data.longest:
        return
    yield from _forms(pieces, data)
    yield from _izafats(pieces, lexicon, data)
    yield from _drops(pieces, data)
    yield from _moves(pieces, data)


def _replaced(pieces: Sequence[_Piece], i: int, word: str) -> str:
    changed = _Piece(pieces[i].lead, word, pieces[i].trail)
    return _join([*pieces[:i], changed, *pieces[i + 1 :]])


def _forms(pieces: Sequence[_Piece], data: IslahData) -> Iterator[Repair]:
    for i, piece in enumerate(pieces[:-1]):
        for other in data.other_forms.get(piece.bare, ()):
            if piece.izafat and other.endswith("ں"):
                continue  # جانِ, never جاںِ
            word = other + ZER if piece.izafat else other
            yield Repair(RepairKind.FORM, _replaced(pieces, i, word), piece.word, word)


def _izafats(
    pieces: Sequence[_Piece], lexicon: Lexicon, data: IslahData
) -> Iterator[Repair]:
    def persian(word: str) -> bool:
        """Whether a word may stand on either side of an izafat."""
        if word in data.izafat_words:
            return True
        if word in data.lean_back or not _NOT_PERSIAN.isdisjoint(word):
            return False
        full = f"{word[:-1]}ن" if word.endswith("ں") else word  # ناداں is under نادان
        entries = [e for w in (word, full) if (e := lexicon.lookup(w)) is not None]
        return full in data.izafat_words or any(
            e.language in data.izafat_languages for e in entries
        )

    for i, (piece, following) in enumerate(pairwise(pieces)):
        if piece.izafat:
            word = piece.word[:-1] + (_HE if piece.word[-1] in "ۂۀ" else "")
        elif (
            len(piece.bare) > 1
            and not piece.trail
            and not piece.bare.endswith(("ں", "ے"))
            and following.bare != _WAW
            and persian(piece.bare)
            and persian(following.bare)
        ):
            word = with_izafat(piece.word)
        else:
            continue
        yield Repair(RepairKind.IZAFAT, _replaced(pieces, i, word), piece.word, word)


def with_izafat(word: str) -> str:
    if word[-1] in "او":
        return f"{word}ئے"
    # The he of راہ and مہ is sounded, that of نغمہ is not.
    if word[-1] == _HE and len(strip_marks(word)) > 2 and word[-2] not in _LONG_VOWELS:
        return f"{word[:-1]}ۂ"
    return word + ZER


def _drops(pieces: Sequence[_Piece], data: IslahData) -> Iterator[Repair]:
    for i, piece in enumerate(pieces[:-1]):
        if piece.bare in data.spare and not piece.lead and not piece.trail:
            yield Repair(RepairKind.DROP, _join([*pieces[:i], *pieces[i + 1 :]]), piece.word, "")


def _phrases(pieces: Sequence[_Piece], data: IslahData) -> list[list[_Piece]]:
    """Words that only move together: دلِ ناداں, رنج و غم, زلف کے."""
    found: list[list[_Piece]] = []
    for piece in pieces:
        last = found[-1][-1] if found else None
        if last is not None and (
            last.izafat
            or _WAW in (last.bare, piece.bare)
            or last.bare in data.lean_forward
            or piece.bare in data.lean_back
        ):
            found[-1].append(piece)
        else:
            found.append([piece])
    return found


def _moves(pieces: Sequence[_Piece], data: IslahData) -> Iterator[Repair]:
    *phrases, last = _phrases(pieces, data)
    for i, phrase in enumerate(phrases):
        rest = [*phrases[:i], *phrases[i + 1 :]]
        for at in range(len(rest) + 1):
            if at == i:
                continue
            order = [*rest[:at], phrase, *rest[at:], last]
            yield Repair(
                RepairKind.MOVE,
                _join([p for each in order for p in each]),
                " ".join(p.word for p in phrase),
                rest[at - 1][-1].word if at else "",
                abs(at - i),
            )
