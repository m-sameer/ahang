"""MeterMatcher port: walk every reading of a line through the meter trie.

Exact matching keeps, for each trie node reachable after a word, only the
cheapest way to get there, so the cost does not grow with the number of
reading combinations.  A line that fits no meter falls back to the nearest
ones by edit distance (:mod:`.nearest`).
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from typing import Final

from aruuz.core import (
    WEIGHT_FLEX,
    WEIGHT_LONG,
    WEIGHT_SHORT,
    LicenseUsed,
    MeterCandidate,
    MeterCategory,
    NormalizedLine,
    ScanResult,
    ScoringConfig,
    WordReading,
)

from .licenses import LicenseRules, Option, shortened_final, word_options
from .nearest import NearestMeters
from .registry import MeterForm, TrieNode, YamlMeterRegistry

# On equal scores a classical bahr is the more specific claim than the
# free-count hindi and zamzama meters, which accept far more lines.
_SPECIFICITY: Final = {
    MeterCategory.REGULAR: 0,
    MeterCategory.RUBAI: 1,
    MeterCategory.HINDI: 2,
    MeterCategory.ZAMZAMA: 3,
}

_Cost = tuple[float, int, int]  # penalties, alternative readings, optional licenses


@dataclass(frozen=True)
class _Step:
    """The cheapest way to have read the line up to some word."""

    cost: _Cost = (0.0, 0, 0)
    ends_short: bool = False  # last weight is short by itself, not a flexible one
    previous: _Step | None = None
    licenses: tuple[LicenseUsed, ...] = ()
    weights: tuple[int, ...] = ()  # of the last word read

    def word_weights(self) -> tuple[tuple[int, ...], ...]:
        words: list[tuple[int, ...]] = []
        step = self
        while step.previous is not None:
            words.append(step.weights)
            step = step.previous
        return tuple(reversed(words))

    def all_licenses(self) -> tuple[LicenseUsed, ...]:
        parts: list[tuple[LicenseUsed, ...]] = []
        step: _Step | None = self
        while step is not None:
            parts.append(step.licenses)
            step = step.previous
        return tuple(used for part in reversed(parts) for used in part)


@dataclass(frozen=True)
class _Match:
    form: MeterForm
    step: _Step


class TrieMeterMatcher:
    """Stateless apart from the compiled registry and license rules."""

    def __init__(self, registry: YamlMeterRegistry, rules: LicenseRules) -> None:
        self._registry = registry
        self._rules = rules
        self._nearest = NearestMeters(registry)

    def match(
        self, line: NormalizedLine, readings: tuple[WordReading, ...], config: ScoringConfig
    ) -> ScanResult:
        ranked = self.rank(line, readings, config)
        return self.result(line, readings, ranked, config)

    def rank(
        self, line: NormalizedLine, readings: tuple[WordReading, ...], config: ScoringConfig
    ) -> list[MeterCandidate]:
        """All exact matches, best first; the nearest meters if there are none."""
        if not readings:
            return []
        options = word_options(line, readings, self._rules)
        matches = self._exact(line, options, config)
        if not matches:
            return self._nearest.rank(options, config)

        def key(match: _Match) -> tuple[float, int, int, int, int, int]:
            meter = self._registry.by_slug(match.form.slug)
            _, alternatives, optional = match.step.cost
            return (
                -self._score(match, config),
                _SPECIFICITY[meter.category],
                alternatives,
                optional,
                -meter.usage,
                self._registry.order[meter.slug],
            )

        return [
            MeterCandidate(
                meter=self._registry.by_slug(match.form.slug),
                rank=rank,
                score=self._score(match, config),
                feet_found=match.form.feet,
                matched_feet=len(match.form.feet),
                total_feet=len(match.form.feet),
                licenses=match.step.all_licenses(),
                word_weights=match.step.word_weights(),
            )
            for rank, match in enumerate(sorted(matches, key=key), 1)
        ]

    @staticmethod
    def result(
        line: NormalizedLine,
        readings: tuple[WordReading, ...],
        ranked: Sequence[MeterCandidate],
        config: ScoringConfig,
    ) -> ScanResult:
        """Package ranked candidates; only an exact match can be dominant."""
        top = tuple(ranked[: config.top_k])
        dominant = top[0] if top and not top[0].divergences else None
        return ScanResult(line=line, readings=readings, dominant=dominant, candidates=top)

    def _score(self, match: _Match, config: ScoringConfig) -> float:
        meter = self._registry.by_slug(match.form.slug)
        return (
            config.ordered_foot_match_weight  # every foot matched, whatever their number
            + config.attested_bonus * meter.usage
            + config.meter_priors.get(meter.slug, 0.0)
            + (config.shatr_break_weight if meter.shatr_break is not None else 0.0)
            - match.step.cost[0]
        )

    def _exact(
        self, line: NormalizedLine, options: Sequence[Sequence[Option]], config: ScoringConfig
    ) -> list[_Match]:
        finals = [shortened_final(w, i, self._rules) for i, w in enumerate(line.words)]
        best: dict[str, _Match] = {}
        for shatr, root in self._registry.tries():
            # Keyed by whether the line so far ends in a short of its own:
            # only such a short may be the extra one of an overlong ending.
            frontier: dict[tuple[TrieNode, bool], _Step] = {(root, False): _Step()}
            for word, final in zip(options, finals, strict=True):
                frontier = _advance(frontier, word, final, shatr, config)
                if not frontier:
                    break
            for (node, ends_short), step in frontier.items():
                for ending in node.endings:
                    if ending.overlong_final and not ends_short:
                        continue
                    known = best.get(ending.form.slug)
                    if known is None or step.cost < known.step.cost:
                        best[ending.form.slug] = _Match(ending.form, step)
        return list(best.values())


def _advance(
    frontier: dict[tuple[TrieNode, bool], _Step],
    word: Sequence[Option],
    final: LicenseUsed | None,
    shatr: int | None,
    config: ScoringConfig,
) -> dict[tuple[TrieNode, bool], _Step]:
    reached: dict[tuple[TrieNode, bool], _Step] = {}
    for option in word:
        weights = option.weights
        is_flexible = weights[-1:] == (WEIGHT_FLEX,)
        for (start, ended_short), step in frontier.items():
            ends_short = weights[-1] == WEIGHT_SHORT if weights else ended_short
            for node, used in _walk(start, weights):
                if (
                    shatr is not None
                    and node.depth == shatr + 1
                    and len(weights) >= 2
                    and not ends_short
                ):
                    continue  # the word runs over the shatr break
                licenses = option.licenses
                if is_flexible and used[-1] == WEIGHT_SHORT and final is not None:
                    licenses = (*licenses, final)
                penalty, alternatives, optional = step.cost
                cost = (
                    penalty + sum(config.license_penalties.get(u.kind, 0.0) for u in licenses),
                    alternatives + option.is_alternative,
                    optional + option.optional_licenses,
                )
                key = (node, ends_short)
                known = reached.get(key)
                if known is None or cost < known.cost:
                    reached[key] = _Step(cost, ends_short, step, licenses, used)
    return reached


def _walk(
    node: TrieNode, weights: tuple[int, ...]
) -> Iterator[tuple[TrieNode, tuple[int, ...]]]:
    """Nodes reachable through ``weights``, with the weights used to get there."""
    nodes: list[tuple[TrieNode, tuple[int, ...]]] = [(node, ())]
    for weight in weights:
        choices = (WEIGHT_LONG, WEIGHT_SHORT) if weight == WEIGHT_FLEX else (weight,)
        nodes = [
            (child, (*used, w))
            for n, used in nodes
            for w in choices
            if (child := n.children.get(w)) is not None
        ]
    return iter(nodes)
