"""Nearest meters for a line that fits none, by weighted edit distance.

The line is a lattice (each word offers several weight sequences), the
meters are a trie.  One dynamic-programming row per trie node finds the best
distances; the few winners are then re-aligned to locate each divergence.
"""

from __future__ import annotations

import heapq
from collections.abc import Sequence
from dataclasses import dataclass, replace
from math import inf

from aruuz.core import (
    WEIGHT_FLEX,
    WEIGHT_LONG,
    WEIGHT_SHORT,
    Divergence,
    DivergenceKind,
    LicenseUsed,
    MeterCandidate,
    MeterCategory,
    ScoringConfig,
)

from .licenses import Option
from .registry import MeterForm, TrieNode, YamlMeterRegistry, insert_form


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
            self._candidate(lattice, sequence, form, distance, config, drafting)
            for _, (distance, sequence, form) in nearest[: config.top_k]
        ]
        candidates.sort(key=lambda c: -c.score)  # stable: nearest first on equal scores
        return [replace(c, rank=rank) for rank, c in enumerate(candidates, 1)]

    def _candidate(
        self,
        lattice: _Lattice,
        sequence: tuple[int, ...],
        form: MeterForm,
        distance: float,
        config: ScoringConfig,
        late: bool,
    ) -> MeterCandidate:
        divergences, broken, licenses, word_weights = _align(
            lattice, sequence, form, config, late
        )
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
            licenses=licenses,
            word_weights=word_weights,
        )


def _align(
    lattice: _Lattice,
    sequence: tuple[int, ...],
    form: MeterForm,
    config: ScoringConfig,
    late: bool,
) -> tuple[
    tuple[Divergence, ...], set[int], tuple[LicenseUsed, ...], tuple[tuple[int, ...], ...]
]:
    """Trace the cheapest alignment: divergences, broken feet, licenses, word weights.

    It is traced from the end; ``late`` takes a break there as soon as it can."""
    rows = [_first_row(lattice, config)]
    for weight in sequence:
        rows.append(_next_row(lattice, rows[-1], weight, config))

    found: list[tuple[DivergenceKind | None, int, int, int, int]] = []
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
                    found.append((kind, expected, edge.weight, edge.word, at))
                    at, position = at - 1, edge.source
                    continue
            if is_extra:
                found.append(
                    (DivergenceKind.EXTRA_SYLLABLE, WEIGHT_FLEX, edge.weight, edge.word, at)
                )
                position = edge.source
                continue
        found.append((DivergenceKind.MISSING_SYLLABLE, sequence[at - 1], WEIGHT_FLEX, word, at))
        at -= 1

    divergences: list[Divergence] = []
    broken: set[int] = set()
    words: list[list[int]] = [[] for _ in used]
    index = 0  # into the weights the line actually has
    for kind, expected, actual, word_index, meter_at in reversed(found):
        if kind is not None:
            divergences.append(
                Divergence(kind, index, expected, actual, word_index, _NOTES[kind])
            )
            broken.add(_foot_at(form, max(meter_at - 1, 0)))
        if kind is not DivergenceKind.MISSING_SYLLABLE:
            # A flexible syllable counts as what the meter wants, and as long
            # where the meter has no syllable to compare it with.
            words[word_index].append(actual or expected or WEIGHT_LONG)
            index += 1
    licenses = tuple(u for part in reversed(used) for u in part)
    return tuple(divergences), broken, licenses, tuple(map(tuple, words))


_NOTES = {
    DivergenceKind.SYLLABLE_MISMATCH: "the meter needs a different weight here",
    DivergenceKind.EXTRA_SYLLABLE: "the meter has no syllable here",
    DivergenceKind.MISSING_SYLLABLE: "the line has no syllable here",
}


def _foot_at(form: MeterForm, index: int) -> int:
    return next((i for i, end in enumerate(form.foot_breaks) if index < end), len(form.feet) - 1)
