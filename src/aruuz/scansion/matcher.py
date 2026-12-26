"""MeterMatcher port: walk every reading of a line through the meter trie.

Exact matching keeps, for each trie node reachable after a word, only the
cheapest way to get there, so the cost does not grow with the number of
reading combinations.  A line that fits no meter falls back to the nearest
ones by edit distance (:mod:`.nearest`).
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass
from types import MappingProxyType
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

from .licenses import (
    LicenseRules,
    Option,
    rare_options,
    rare_words,
    shortened_final,
    word_options,
)
from .nearest import NearestMeters
from .registry import MeterForm, TrieNode, YamlMeterRegistry, insert_form
from .syllables import Weights
from .taqti import meter_family

# On equal scores a classical bahr is the more specific claim than the
# free-count hindi and zamzama meters, which accept far more lines.
_SPECIFICITY: Final = {
    MeterCategory.REGULAR: 0,
    MeterCategory.RUBAI: 1,
    MeterCategory.HINDI: 2,
    MeterCategory.ZAMZAMA: 3,
}

# Meters that count beats instead of fixing a pattern.
FREE_COUNT: Final = frozenset({MeterCategory.HINDI, MeterCategory.ZAMZAMA})

# penalties, alternative readings, optional licenses, and longer words whose
# final vowel is scanned short
_Cost = tuple[float, int, int, int]
# A trie node; whether the line so far ends in a short of its own; whether the
# last word was joined to the article of the next one, which must then follow.
_State = tuple["TrieNode", bool, bool]


@dataclass(frozen=True)
class _Step:
    """The cheapest way to have read the line up to some word."""

    cost: _Cost = (0.0, 0, 0, 0)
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


@dataclass(frozen=True)
class Target:
    """A few meters compiled on their own, to hold lines against."""

    tries: tuple[tuple[int | None, TrieNode], ...]  # by shatr break
    whole: TrieNode  # all of them, for the nearest


class TrieMeterMatcher:
    """Stateless apart from the compiled registry and license rules."""

    def __init__(
        self,
        registry: YamlMeterRegistry,
        rules: LicenseRules,
        rare: Mapping[str, tuple[Weights, ...]],
        homographs: Mapping[str, tuple[Weights, ...]] = MappingProxyType({}),
    ) -> None:
        self._registry = registry
        self._rules = rules
        self._rare = rare  # by word: readings tried only within a known meter
        self._homographs = homographs  # the same, if the word has marks that allow them
        self._nearest = NearestMeters(registry)
        families: dict[str, list[str]] = {}
        for meter in registry.meters():
            families.setdefault(meter_family(meter), []).append(meter.slug)
        self._families = {name: self.target(slugs) for name, slugs in families.items()}
        self.only_for_poems: Final[Mapping[str, Target]] = MappingProxyType(
            {slug: self.target([slug]) for slug in registry.only_for_poems}
        )

    @property
    def canonical(self) -> frozenset[str]:
        return self._registry.canonical

    def is_free_count(self, slug: str) -> bool:
        return self._registry.by_slug(slug).category in FREE_COUNT

    def family(self, slug: str) -> str:
        return meter_family(self._registry.by_slug(slug))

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

        def key(match: _Match) -> tuple[float, int, int, int, int, int, int]:
            meter = self._registry.by_slug(match.form.slug)
            _, alternatives, optional, elided = match.step.cost
            return (
                -self._score(match, config),
                _SPECIFICITY[meter.category],
                alternatives,
                optional,
                -meter.usage,
                elided,
                self._registry.order[meter.slug],
            )

        return [
            self._candidate(match, rank, config)
            for rank, match in enumerate(sorted(matches, key=key), 1)
        ]

    def within_meter(
        self,
        line: NormalizedLine,
        readings: tuple[WordReading, ...],
        slug: str,
        config: ScoringConfig,
    ) -> MeterCandidate | None:
        """The line in the meter ``slug``, if one rare reading brings it there: an
        izafat the printer left out, a word that is usually another, or a rare
        form of the meter itself.  Only for a meter that is known otherwise:
        tried against every meter, such a reading finds a wrong one as often as
        the right one."""
        options = word_options(line, readings, self._rules)
        changed = [*rare_words(line, options, self._rare, self._homographs)]
        # A meter of free count fits too much for an izafat to mean anything.
        if self._registry.by_slug(slug).category not in FREE_COUNT:
            changed.extend(rare_options(line, readings, options, self._rules))
        found = [
            match
            for each in changed
            for match in self._exact(line, each, config)
            if match.form.slug == slug
        ]
        if not found and (rare := self._registry.rare_trie(slug)) is not None:
            shatr = self._registry.by_slug(slug).shatr_break
            found = self._exact(line, options, config, [(shatr, rare)])
        if not found:
            return None
        return self._candidate(min(found, key=lambda m: m.step.cost), 1, config)

    def nearest_in(
        self,
        line: NormalizedLine,
        readings: tuple[WordReading, ...],
        slug: str,
        config: ScoringConfig,
    ) -> MeterCandidate | None:
        """Where a line leaves the meter ``slug``, or one that counts as the same."""
        meter = self._registry.by_slug(slug)
        if not readings or meter.category in FREE_COUNT:
            return None
        same = self._families[meter_family(meter)]
        options = word_options(line, readings, self._rules)
        near = next(iter(self._nearest.rank(options, config, same.whole)), None)
        return near if near is not None and near.divergences else None

    def target(self, slugs: Iterable[str]) -> Target:
        tries: dict[int | None, TrieNode] = {}
        whole = TrieNode(0)
        for form in (form for slug in slugs for form in self._registry.forms(slug)):
            insert_form(tries.setdefault(form.shatr_break, TrieNode(0)), form)
            insert_form(whole, form)
        return Target(tuple(tries.items()), whole)

    def fit(
        self,
        line: NormalizedLine,
        readings: tuple[WordReading, ...],
        target: Target,
        config: ScoringConfig,
    ) -> MeterCandidate | None:
        """The line in one of the target's meters, if it fits one."""
        if not readings:
            return None
        found = self._exact(line, word_options(line, readings, self._rules), config, target.tries)
        if not found:
            return None
        return self._candidate(min(found, key=lambda m: m.step.cost), 1, config)

    def nearest(
        self,
        line: NormalizedLine,
        readings: tuple[WordReading, ...],
        target: Target,
        config: ScoringConfig,
    ) -> MeterCandidate | None:
        """Where a line that does not fit leaves the target's meters."""
        if not readings:
            return None
        options = word_options(line, readings, self._rules)
        return next(iter(self._nearest.rank(options, config, target.whole, drafting=True)), None)

    def _candidate(self, match: _Match, rank: int, config: ScoringConfig) -> MeterCandidate:
        return MeterCandidate(
            meter=self._registry.by_slug(match.form.slug),
            rank=rank,
            score=self._score(match, config),
            feet_found=match.form.feet,
            matched_feet=len(match.form.feet),
            total_feet=len(match.form.feet),
            licenses=match.step.all_licenses(),
            word_weights=match.step.word_weights(),
        )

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
        self,
        line: NormalizedLine,
        options: Sequence[Sequence[Option]],
        config: ScoringConfig,
        tries: Iterable[tuple[int | None, TrieNode]] | None = None,
    ) -> list[_Match]:
        finals = [shortened_final(w, i, self._rules) for i, w in enumerate(line.words)]
        best: dict[str, _Match] = {}
        for shatr, root in self._registry.tries() if tries is None else tries:
            # Keyed by whether the line so far ends in a short of its own:
            # only such a short may be the extra one of an overlong ending.
            frontier: dict[_State, _Step] = {(root, False, False): _Step()}
            for word, final in zip(options, finals, strict=True):
                frontier = _advance(frontier, word, final, shatr, config)
                if not frontier:
                    break
            for (node, ends_short, joining), step in frontier.items():
                if joining:
                    continue
                for ending in node.endings:
                    if ending.overlong_final and not ends_short:
                        continue
                    known = best.get(ending.form.slug)
                    if known is None or step.cost < known.step.cost:
                        best[ending.form.slug] = _Match(ending.form, step)
        return list(best.values())


def _advance(
    frontier: dict[_State, _Step],
    word: Sequence[Option],
    final: LicenseUsed | None,
    shatr: int | None,
    config: ScoringConfig,
) -> dict[_State, _Step]:
    reached: dict[_State, _Step] = {}
    for option in word:
        weights = option.weights
        is_flexible = weights[-1:] == (WEIGHT_FLEX,)
        for (start, ended_short, joining), step in frontier.items():
            if joining != option.is_joined:
                continue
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
                is_elided = False
                if is_flexible and used[-1] == WEIGHT_SHORT and final is not None:
                    is_elided = len(weights) > 1  # one syllable is free either way
                    licenses = (*licenses, final)
                penalty, alternatives, optional, elided = step.cost
                cost = (
                    penalty + sum(config.license_penalties.get(u.kind, 0.0) for u in licenses),
                    alternatives + option.is_alternative,
                    optional + option.optional_licenses,
                    elided + is_elided,
                )
                key = (node, ends_short, option.joins_next)
                known = reached.get(key)
                if known is None or cost < known.cost:
                    reached[key] = _Step(cost, ends_short, step, licenses, used)
    return reached


def _walk(node: TrieNode, weights: tuple[int, ...]) -> Iterator[tuple[TrieNode, tuple[int, ...]]]:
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
