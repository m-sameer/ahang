"""Finds the radif and, before it, the qafiya word of every line."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from aruuz.core import NormalizedLine
from aruuz.core.models import CharSpan
from aruuz.scansion.letters import strip_marks


@dataclass(frozen=True)
class Word:
    surface: str
    span: CharSpan

    @property
    def bare(self) -> str:
        return strip_marks(self.surface)

    def cut(self, at: int) -> tuple[Word, CharSpan]:
        """The part before the bare letter ``at``, and the span of the rest."""
        kept = seen = 0
        for kept, char in enumerate(self.surface):  # noqa: B007
            if seen == at and strip_marks(char):
                break
            seen += bool(strip_marks(char))
        if len(self.surface) != self.span.length:  # respelled: no exact place in the raw text
            return Word(self.surface[:kept], self.span), self.span
        middle = self.span.start + kept
        head = Word(self.surface[:kept], CharSpan(self.span.start, middle))
        return head, CharSpan(middle, self.span.end)


@dataclass(frozen=True)
class Ending:
    """How one line ends.  ``word`` is None if the line lacks the radif."""

    word: Word | None
    radif: CharSpan | None = None
    inside: bool = False  # the radif begins within the qafiya word


def words_of(line: NormalizedLine) -> tuple[Word, ...]:
    """Words as the poet wrote them: scansion may have cut one in two."""
    words: list[Word] = []
    for token in line.words:
        if words and words[-1].span.end == token.span.start:
            last = words.pop()
            span = CharSpan(last.span.start, token.span.end)
            words.append(Word(last.surface + token.surface, span))
        else:
            words.append(Word(token.surface, token.span))
    return tuple(words)


def find_radifs(lines: Sequence[Sequence[Word]], share: float) -> tuple[tuple[str, ...], ...]:
    """Every run of final words that enough lines have in common, longest first.

    The last one is empty, for a poem without a radif.
    """
    found: dict[tuple[str, ...], None] = {}
    for line in lines[:2]:
        for size in range(1, len(line)):
            radif = tuple(w.bare for w in line[-size:])
            having = sum(
                len(other) > size and all(map(_same, other[-size:], line[-size:]))
                for other in lines
            )
            if having < 2 or having < share * len(lines):
                break
            found[radif] = None
    return (*sorted(found, key=len, reverse=True), ())


def _same(a: Word, b: Word) -> bool:
    """The same letters, and no marks that say otherwise (جَست, جُست)."""
    marked = a.surface != a.bare and b.surface != b.bare
    return a.surface == b.surface if marked else a.bare == b.bare


def split_ending(line: Sequence[Word], radif: Sequence[str]) -> Ending:
    if not line:
        return Ending(None)
    if not radif:
        return Ending(line[-1])
    letters, wanted = "".join(w.bare for w in line), "".join(radif)
    at = len(letters) - len(wanted)
    if at <= 0 or not letters.endswith(wanted):
        return Ending(None)
    end = line[-1].span.end
    for i, word in enumerate(line):
        if at < len(word.bare):
            if at == 0:
                return Ending(line[i - 1], CharSpan(word.span.start, end))
            head, rest = word.cut(at)
            return Ending(head, CharSpan(rest.start, end), inside=True)
        at -= len(word.bare)
    return Ending(None)
