"""The place where a line breaks: the fewest neighbouring words that must change.

A line goes wrong by words: one is left out, put in or mistaken, or two are
swapped.  So a break is a run of words, all others being in the meter as they
stand; an empty run is a gap where a word is missing.  Counting syllables alone
spreads one such fault over words that are sound.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from typing import Final

from aruuz.core import WEIGHT_FLEX

from .licenses import Option
from .marks import fits

type Weights = tuple[int, ...]
type Options = Sequence[Sequence[Option]]

# More words than this are more than one fault.
_MOST_WORDS: Final = 2
# The syllables one missing word can have.  At the end of a line that is still
# being written any number may be missing.
_LONGEST_GAP: Final = 4


@dataclass(frozen=True, order=True)
class Place:
    """A break, and what the meter has there: words ``first`` to ``first + words``
    stand where it has its syllables ``start`` to ``end``."""

    words: int
    cost: int  # syllables that differ
    first: int
    start: int
    end: int


def shortest_breaks(options: Options, meter: Weights, drafting: bool = False) -> list[Place]:
    """Every break of the fewest words and then syllables, in the order of the line;
    none if the line has more than one fault."""
    before, after = _from_start(options, meter), _from_end(options, meter)
    count = len(options)
    for words in range(min(_MOST_WORDS, count) + 1):
        found: list[Place] = []
        for first in range(count - words + 1):
            ends = [
                (i, j)
                for i in before[first]
                for j in after[first + words]
                if i <= j and (words or j - i <= _LONGEST_GAP or (drafting and first == count))
            ]
            own = _spelled(options[first : first + words]) if ends else set[Weights]()
            found.extend(Place(words, _distance(own, meter[i:j]), first, i, j) for i, j in ends)
        if found:
            least = min(each.cost for each in found)
            return sorted(each for each in found if each.cost == least)
    return []


# A word joined to the next by its article cannot be parted from it, so a run
# begins and ends only where no such join is open.


def _from_start(options: Options, meter: Weights) -> list[set[int]]:
    """By number of words from the start: the syllables of the meter they can fill."""
    reached = {(0, False)}
    found = [{0}]
    for choices in options:
        reached = {
            (at + len(o.weights), o.joins_next)
            for at, joined in reached
            for o in choices
            if o.is_joined == joined and fits(o.weights, meter[at : at + len(o.weights)])
        }
        found.append({at for at, joined in reached if not joined})
    return found


def _from_end(options: Options, meter: Weights) -> list[set[int]]:
    """By word: where in the meter the line can go on from it to the end."""
    reached = {(len(meter), False)}
    found = [{len(meter)}]
    for choices in reversed(options):
        reached = {
            (at - len(o.weights), o.is_joined)
            for at, joined in reached
            for o in choices
            if o.joins_next == joined
            and len(o.weights) <= at
            and fits(o.weights, meter[at - len(o.weights) : at])
        }
        found.append({at for at, joined in reached if not joined})
    return found[::-1]


def _distance(spelled: Iterable[Weights], meter: Weights) -> int:
    return min((_edits(own, meter) for own in spelled), default=len(meter))


def _spelled(options: Options) -> set[Weights]:
    """Every way to read the words, without their licenses."""

    def follow(rest: Options, joined: bool) -> Iterator[Weights]:
        if not rest:
            if not joined:
                yield ()
            return
        for option in rest[0]:
            if option.is_joined == joined:
                for tail in follow(rest[1:], option.joins_next):
                    yield (*option.weights, *tail)

    return set(follow(options, False))


def _edits(own: Weights, meter: Weights) -> int:
    row = list(range(len(meter) + 1))
    for i, weight in enumerate(own, 1):
        corner, row[0] = row[0], i
        for j, wanted in enumerate(meter, 1):
            swap = corner + (weight not in (wanted, WEIGHT_FLEX))
            corner, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, swap)
    return row[-1]
