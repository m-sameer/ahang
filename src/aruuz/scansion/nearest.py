"""Nearest meters for a line that fits none, by weighted edit distance.

The line is a lattice (each word offers several weight sequences), the
meters are a trie.  One dynamic-programming row per trie node finds the best
distances; the few winners are then re-aligned to locate each divergence, at the
shortest break if there is one (``breaks``).
"""

from __future__ import annotations

import heapq
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, replace
from math import inf

from aruuz.core import (
    WEIGHT_FLEX,
    WEIGHT_LONG,
    WEIGHT_SHORT,
    Break,
    Divergence,
    DivergenceKind,
    LicenseUsed,
    MeterCandidate,
    MeterCategory,
    ScoringConfig,
)

from .breaks import Options, Place, Weights, shortest_breaks
from .licenses import Option
from .registry import Ending, MeterForm, TrieNode, YamlMeterRegistry, insert_form


@dataclass(frozen=True)
class _Edge:
    """``weight`` is None for the bookkeeping edges between words."""

    source: int
    weight: int | None
    word: int
    option: Option


class _Lattice:
    """Positions in topological order; ``incoming[p]`` leads into ``p``."""

    def __init__(self, options: Sequence[Sequence[Option]]) -> None:
        self.incoming: list[list[_Edge]] = [[]]
        self.ends_short = False  # whether the line can end in a short of its own
        # Where words meet, by whether the next one is joined to the last by
        # its article; the plain boundary comes last, so it ends the line.
        boundary = {False: 0}
        for word, choices in enumerate(options):
            ends: dict[bool, list[_Edge]] = {True: [], False: []}
            for option in choices:
                if option.is_joined not in boundary:
                    continue
                at = boundary[option.is_joined]
                for weight in option.weights:
                    self.incoming.append([_Edge(at, weight, word, option)])
                    at = len(self.incoming) - 1
                ends[option.joins_next].append(_Edge(at, None, word, option))
            # A word without syllables leaves the ending to the one before it.
            if any(option.weights for option in choices):
                self.ends_short = any(o.weights[-1:] == (WEIGHT_SHORT,) for o in choices)
            boundary = {}
            for joining, edges in ends.items():
                if edges:
                    self.incoming.append(edges)
                    boundary[joining] = len(self.incoming) - 1


def _first_row(lattice: _Lattice, config: ScoringConfig) -> list[float]:
    row = [0.0]
    for edges in lattice.incoming[1:]:
        row.append(
            min(
                row[e.source] + (0.0 if e.weight is None else config.extra_syllable_cost)
                for e in edges
            )
        )
    return row


def _next_row(
    lattice: _Lattice, above: list[float], weight: int, config: ScoringConfig
) -> list[float]:
    """Distances after the meter's next ``weight``."""
    missing, extra, mismatch = (
        config.missing_syllable_cost,
        config.extra_syllable_cost,
        config.mismatch_cost,
    )
    row = [above[0] + missing]
    for position in range(1, len(above)):
        edges = lattice.incoming[position]
        if edges[0].weight is None:
            row.append(min([row[e.source] for e in edges]))
            continue
        edge = edges[0]
        same = edge.weight in (weight, WEIGHT_FLEX)
        row.append(
            min(
                above[position] + missing,
                row[edge.source] + extra,
                above[edge.source] + (0.0 if same else mismatch),
            )
        )
    return row


def _walk(node: TrieNode, path: Weights = ()) -> Iterator[tuple[Weights, Ending]]:
    for ending in node.endings:
        yield path, ending
    for weight, child in node.children.items():
        yield from _walk(child, (*path, weight))


class NearestMeters:
    """Edit-distance search over the regular and rubāʿī meters.

    The hindi and zamzama meters are left out: they accept so many shapes
    that "nearly" one of them says nothing about a line.
    """

    def __init__(self, registry: YamlMeterRegistry) -> None:
        self._registry = registry
        self._root = TrieNode(0)
        for meter in registry.meters():
            if meter.category in (MeterCategory.REGULAR, MeterCategory.RUBAI):
                for form in registry.forms(meter.slug):
                    insert_form(self._root, form)
        self._endings: dict[str, list[tuple[Weights, Ending]]] = {}
        for sequence, ending in _walk(self._root):
            self._endings.setdefault(ending.form.slug, []).append((sequence, ending))

    def rank(
        self,
        options: Sequence[Sequence[Option]],
        config: ScoringConfig,
        root: TrieNode | None = None,
        drafting: bool = False,
    ) -> list[MeterCandidate]:
        """The ``top_k`` nearest meters within ``max_edit_distance``, of all of
        them or of those under ``root``.

        ``drafting``: for a line still being written.  Of equal alignments the one
        that breaks last is given, so that all before the break is in the meter; and,
        as in the matcher, the extra short a line may end in must be a short of its
        own, not a weakened vowel."""
        lattice = _Lattice(options)
        best: dict[str, tuple[float, tuple[int, ...], MeterForm]] = {}
        # Distances of the current top_k, worst first, to prune the search.
        worst: list[float] = []

        def limit() -> float:
            full = len(worst) == config.top_k
            return min(config.max_edit_distance, -worst[0] if full else inf)

        stack: list[tuple[TrieNode, list[float], tuple[int, ...]]] = [
            (root or self._root, _first_row(lattice, config), ())
        ]
        while stack:
            node, row, path = stack.pop()
            distance = row[-1]
            for ending in node.endings if distance <= limit() else ():
                if drafting and ending.overlong_final and not lattice.ends_short:
                    continue
                slug = ending.form.slug
                if slug not in best:
                    heapq.heappush(worst, -distance)
                    if len(worst) > config.top_k:
                        heapq.heappop(worst)
                elif distance >= best[slug][0]:
                    continue
                best[slug] = (distance, path, ending.form)
            for weight, child in node.children.items():
                following = _next_row(lattice, row, weight, config)
                if min(following) <= limit():
                    stack.append((child, following, (*path, weight)))

        order = self._registry.order
        nearest = sorted(best.items(), key=lambda item: (item[1][0], order[item[0]]))
        candidates = [
            self._candidate(options, sequence, form, distance, config, drafting)
            for _, (distance, sequence, form) in nearest[: config.top_k]
        ]
        candidates.sort(key=lambda c: -c.score)  # stable: nearest first on equal scores
        return [replace(c, rank=rank) for rank, c in enumerate(candidates, 1)]

    def _candidate(
        self,
        options: Options,
        sequence: Weights,
        form: MeterForm,
        distance: float,
        config: ScoringConfig,
        drafting: bool,
    ) -> MeterCandidate:
        """If one break accounts for all that is wrong, it is shown there; else by
        the cheapest alignment."""
        places = self._places(options, form.slug, drafting) if distance else []
        if places:
            # Of equals the last, so that all before it is in the meter.
            place, sequence, form = max(places, key=lambda each: each[0].first)
            trace = _trace_around(place, options, sequence, config, drafting)
        else:
            trace = _trace(options, sequence, config, drafting)
        divergences, broken, word_weights = _describe(trace, form)
        meter = self._registry.by_slug(form.slug)
        matched = len(form.feet) - len(broken)
        return MeterCandidate(
            meter=meter,
            rank=1,  # set once all candidates are scored
            score=config.ordered_foot_match_weight * matched / len(form.feet)
            + config.meter_priors.get(meter.slug, 0.0)
            - distance,
            feet_found=form.feet,
            matched_feet=matched,
            total_feet=len(form.feet),
            divergences=divergences,
            licenses=tuple(license_ for used in trace[1] for license_ in used),
            word_weights=word_weights,
            breaks=tuple(
                Break(first, words)
                for first, words in sorted({(p.first, p.words) for p, _, _ in places})
            ),
        )

    def _places(
        self, options: Options, slug: str, drafting: bool
    ) -> list[tuple[Place, Weights, MeterForm]]:
        """The shortest breaks against any form of the meter."""
        ends_short = not drafting or _Lattice(options).ends_short
        found = [
            (place, sequence, ending.form)
            for sequence, ending in self._endings.get(slug, ())
            if ends_short or not ending.overlong_final
            for place in shortest_breaks(options, sequence, drafting)
        ]
        least = min(((p.words, p.cost) for p, _, _ in found), default=None)
        return [each for each in found if (each[0].words, each[0].cost) == least]


@dataclass(frozen=True)
class _Fault:
    """One step of an alignment; ``kind`` is None where line and meter agree."""

    kind: DivergenceKind | None
    expected: int
    actual: int
    word: int
    at: int  # syllables of the meter up to and with this one


type _Trace = tuple[list[_Fault], list[tuple[LicenseUsed, ...]]]  # by word, the licenses


def _trace(options: Options, sequence: Weights, config: ScoringConfig, late: bool) -> _Trace:
    """The cheapest alignment, in the order of the line.

    It is traced from the end; ``late`` takes a break there as soon as it can."""
    lattice = _Lattice(options)
    rows = [_first_row(lattice, config)]
    for weight in sequence:
        rows.append(_next_row(lattice, rows[-1], weight, config))

    found: list[_Fault] = []
    used: list[tuple[LicenseUsed, ...]] = []
    at, position, word = len(sequence), len(rows[0]) - 1, -1
    while at or position:
        here = rows[at][position]
        edges = lattice.incoming[position]
        if edges and edges[0].weight is None:
            edge = next(e for e in edges if rows[at][e.source] == here)
            used.append(edge.option.licenses)
            position, word = edge.source, edge.word
            continue
        edge = edges[0] if edges else None
        lacks = at > 0 and rows[at - 1][position] + config.missing_syllable_cost == here
        if edge is not None and edge.weight is not None and not (late and lacks):
            is_extra = rows[at][edge.source] + config.extra_syllable_cost == here
            if at and not (late and is_extra):
                expected = sequence[at - 1]
                same = edge.weight in (expected, WEIGHT_FLEX)
                step = 0.0 if same else config.mismatch_cost
                if rows[at - 1][edge.source] + step == here:
                    kind = None if same else DivergenceKind.SYLLABLE_MISMATCH
                    found.append(_Fault(kind, expected, edge.weight, edge.word, at))
                    at, position = at - 1, edge.source
                    continue
            if is_extra:
                extra = DivergenceKind.EXTRA_SYLLABLE
                found.append(_Fault(extra, WEIGHT_FLEX, edge.weight, edge.word, at))
                position = edge.source
                continue
        missing = DivergenceKind.MISSING_SYLLABLE
        found.append(_Fault(missing, sequence[at - 1], WEIGHT_FLEX, word, at))
        at -= 1
    return found[::-1], used[::-1]


def _trace_around(
    place: Place, options: Options, sequence: Weights, config: ScoringConfig, late: bool
) -> _Trace:
    """The alignment that leaves the meter only at ``place``."""
    last = place.first + place.words
    found: list[_Fault] = []
    used: list[tuple[LicenseUsed, ...]] = []
    for words, syllables in (
        (slice(0, place.first), slice(0, place.start)),
        (slice(place.first, last), slice(place.start, place.end)),
        (slice(last, None), slice(place.end, None)),
    ):
        faults, licenses = _trace(options[words], sequence[syllables], config, late)
        # A gap belongs to the word before it.
        found.extend(
            replace(f, word=max(words.start + f.word, 0), at=syllables.start + f.at) for f in faults
        )
        used.extend(licenses)
    return found, used


def _describe(
    trace: _Trace, form: MeterForm
) -> tuple[tuple[Divergence, ...], set[int], tuple[tuple[int, ...], ...]]:
    """Divergences, broken feet, and the weights of each word."""
    found, used = trace
    divergences: list[Divergence] = []
    broken: set[int] = set()
    words: list[list[int]] = [[] for _ in used]
    index = 0  # into the weights the line actually has
    for fault in found:
        kind, expected, actual = fault.kind, fault.expected, fault.actual
        if kind is not None:
            divergences.append(Divergence(kind, index, expected, actual, fault.word, _NOTES[kind]))
            broken.add(_foot_at(form, max(fault.at - 1, 0)))
        if kind is not DivergenceKind.MISSING_SYLLABLE:
            # A flexible syllable counts as what the meter wants, and as long
            # where the meter has no syllable to compare it with.
            words[fault.word].append(actual or expected or WEIGHT_LONG)
            index += 1
    return tuple(divergences), broken, tuple(map(tuple, words))


_NOTES = {
    DivergenceKind.SYLLABLE_MISMATCH: "the meter needs a different weight here",
    DivergenceKind.EXTRA_SYLLABLE: "the meter has no syllable here",
    DivergenceKind.MISSING_SYLLABLE: "the line has no syllable here",
}


def _foot_at(form: MeterForm, index: int) -> int:
    return next((i for i, end in enumerate(form.foot_breaks) if index < end), len(form.feet) - 1)
