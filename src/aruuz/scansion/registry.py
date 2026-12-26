"""MeterRegistry port: YAML declarations compiled into a deterministic trie.

A *form* is one concrete weight sequence of a meter.  Most meters have one;
mora-equivalent meters have one per choice of split longs.  Each form is
accepted as declared, with an overlong final syllable (sakin-e-zaid), and,
where it has a shatr break, with an overlong syllable at the break.  The
rubāʿī meters declare their overlong endings themselves.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from functools import cached_property
from itertools import accumulate, product
from pathlib import Path
from types import MappingProxyType

from aruuz.core import WEIGHT_LONG, WEIGHT_SHORT, Meter, MeterCategory, ZihafStep

from .meter_data import Foot, MeterData, MeterDataError, MeterDecl, Rukn, load_meter_data


@dataclass(frozen=True)
class MeterForm:
    """One concrete realization of a meter."""

    slug: str
    weights: tuple[int, ...]
    feet: tuple[str, ...]  # roman names
    foot_breaks: tuple[int, ...]
    shatr_break: int | None
    legacy_ids: tuple[int, ...]
    declares_overlong: bool = False  # overlong endings are meters of their own (rubāʿī)


@dataclass(frozen=True)
class Ending:
    """A form ends at a trie node, possibly with extra overlong shorts."""

    form: MeterForm
    overlong_final: bool
    overlong_shatr: bool


@dataclass(eq=False)
class TrieNode:
    """A weight-sequence prefix; mutable only while compiling."""

    depth: int
    children: dict[int, TrieNode] = field(default_factory=dict)
    endings: list[Ending] = field(default_factory=list)


class YamlMeterRegistry:
    """Compiled once at construction, read-only afterwards."""

    def __init__(self, data_dir: Path) -> None:
        self._data = load_meter_data(data_dir)
        self._meters: dict[str, Meter] = {}
        self._forms: dict[str, tuple[MeterForm, ...]] = {}
        by_id: dict[int, list[Meter]] = {}
        by_name: dict[str, list[Meter]] = {}
        # Keyed by shatr break: a break constrains where words may end, so
        # those meters cannot share nodes with the unbroken ones.
        self._tries: dict[int | None, TrieNode] = {}
        self._rare_tries: dict[str, TrieNode] = {}
        for decl in self._data.meters:
            forms = tuple(self._compile_forms(decl))
            meter = self._compile_meter(decl, forms[0])
            self._meters[meter.slug] = meter
            self._forms[meter.slug] = forms
            refs = [r for part in (decl, *decl.variants) for r in part.legacy]
            for ident in dict.fromkeys(r.id for r in refs):
                by_id.setdefault(ident, []).append(meter)
            for name in dict.fromkeys(r.name_urdu for r in refs):
                by_name.setdefault(name, []).append(meter)
            for form in forms:
                if not decl.only_for_poems:
                    insert_form(self._tries.setdefault(form.shatr_break, TrieNode(0)), form)
            for form in _rare_forms(self._data, decl, forms):
                insert_form(self._rare_tries.setdefault(meter.slug, TrieNode(0)), form)
        self._by_id = {k: tuple(v) for k, v in by_id.items()}
        self._by_name = {k: tuple(v) for k, v in by_name.items()}

    # --- port ---------------------------------------------------------------

    def meters(self) -> tuple[Meter, ...]:
        return tuple(self._meters.values())

    def by_slug(self, slug: str) -> Meter:
        return self._meters[slug]

    def by_legacy_id(self, legacy_id: int) -> tuple[Meter, ...]:
        return self._by_id.get(legacy_id, ())

    # --- used by the matcher and the eval -----------------------------------

    def by_legacy_name(self, name_urdu: str) -> tuple[Meter, ...]:
        """Meters a legacy display name refers to (names are ambiguous, C-1)."""
        return self._by_name.get(name_urdu, ())

    def forms(self, slug: str) -> tuple[MeterForm, ...]:
        return self._forms[slug]

    @cached_property
    def rukn_names(self) -> Mapping[str, str]:
        """Roman foot name → Urdu foot name."""
        return MappingProxyType({r.roman: r.urdu for r in self._data.arkan.values()})

    @property
    def rukn_weights(self) -> Mapping[str, tuple[int, ...]]:
        """Weights of each foot, keyed by the roman name used in ``Meter.feet``."""
        return MappingProxyType({r.roman: r.weights for r in self._data.arkan.values()})

    @property
    def zihaf_names(self) -> Mapping[str, str]:
        """Urdu name of each zihaf, keyed by the slug used in ``Meter.lineage``."""
        return MappingProxyType({slug: z.urdu for slug, z in self._data.zihafat.items()})

    @cached_property
    def order(self) -> Mapping[str, int]:
        """Canonical position of each meter, the last-resort tie-break."""
        return MappingProxyType({slug: i for i, slug in enumerate(self._meters)})

    def tries(self) -> Iterable[tuple[int | None, TrieNode]]:
        return self._tries.items()

    @cached_property
    def canonical(self) -> frozenset[str]:
        """Classical meters that a poem is taken to be in where another fits as well."""
        return frozenset(decl.slug for decl in self._data.meters if decl.canonical)

    @cached_property
    def only_for_poems(self) -> tuple[str, ...]:
        """Meters that are offered to a poem as a whole; not in :meth:`tries`."""
        return tuple(decl.slug for decl in self._data.meters if decl.only_for_poems)

    def rare_trie(self, slug: str) -> TrieNode | None:
        """Forms of a meter that are too loose to be offered to every line; not
        in :meth:`tries`."""
        return self._rare_tries.get(slug)

    def trie_signature(self) -> tuple[object, ...]:
        """Structural fingerprint, for determinism checks."""

        def walk(node: TrieNode) -> tuple[object, ...]:
            return (tuple(node.endings), tuple((w, walk(c)) for w, c in node.children.items()))

        return tuple((shatr, walk(root)) for shatr, root in self._tries.items())

    # --- compilation --------------------------------------------------------

    def _compile_meter(self, decl: MeterDecl, form: MeterForm) -> Meter:
        return Meter(
            slug=decl.slug,
            name_urdu=decl.name_urdu,
            name_roman=decl.name_roman,
            feet=form.feet,
            pattern=form.weights,
            foot_breaks=form.foot_breaks,
            category=decl.category,
            legacy_id=form.legacy_ids[0] if form.legacy_ids else None,
            lineage=tuple(self._lineage(decl)),
            shatr_break=form.shatr_break,
            usage=decl.usage,
            mora_equivalence=decl.mora_equivalence is not None,
        )

    def _lineage(self, decl: MeterDecl) -> Iterator[ZihafStep]:
        for i, foot in enumerate(decl.feet):
            for name in foot.via:
                yield ZihafStep(
                    zihafat=name,
                    description=f"foot {i + 1}: {self._data.zihafat[name].description}",
                    source_meter=decl.bahr,
                )

    def _compile_forms(self, decl: MeterDecl) -> Iterator[MeterForm]:
        for part in (decl, *decl.variants):
            whole = _form(self._data, decl, part.feet)
            unsplit = tuple(r.id for r in part.legacy if not r.split)
            split = tuple(r.id for r in part.legacy if r.split)
            yield replace(whole, legacy_ids=unsplit)
            for form in _mora_splits(self._data, decl, whole):
                yield replace(form, legacy_ids=split)


def insert_form(root: TrieNode, form: MeterForm) -> None:
    """Add a form and its overlong realizations under ``root``."""
    shatr = form.shatr_break
    at_ends = (False,) if form.declares_overlong else (False, True)
    ends_overlong = form.declares_overlong and form.weights[-1] == WEIGHT_SHORT
    for at_shatr, at_end in product((False, True) if shatr else (False,), at_ends):
        sequence = list(form.weights)
        if at_shatr and shatr:
            sequence.insert(shatr, WEIGHT_SHORT)
        if at_end:
            sequence.append(WEIGHT_SHORT)
        node = root
        for weight in sequence:
            node = node.children.setdefault(weight, TrieNode(node.depth + 1))
        node.endings.append(
            Ending(form, overlong_final=at_end or ends_overlong, overlong_shatr=at_shatr)
        )


def _form(data: MeterData, decl: MeterDecl, feet: tuple[Foot, ...]) -> MeterForm:
    weights: list[int] = []
    breaks: list[int] = []
    for foot in feet:
        weights.extend(data.arkan[foot.rukn].weights)
        breaks.append(len(weights))
    return MeterForm(
        slug=decl.slug,
        weights=tuple(weights),
        feet=tuple(data.arkan[f.rukn].roman for f in feet),
        foot_breaks=tuple(breaks),
        shatr_break=breaks[decl.shatr_after - 1] if decl.shatr_after else None,
        legacy_ids=(),
        declares_overlong=decl.category is MeterCategory.RUBAI,
    )


def _mora_splits(data: MeterData, decl: MeterDecl, form: MeterForm) -> Iterator[MeterForm]:
    """Every way of splitting the permitted longs into two shorts."""
    rule = decl.mora_equivalence
    if rule is None:
        return
    starts = (0, *form.foot_breaks[:-1])
    nth = 0 if rule.split == "first_long" else 1
    permitted: list[int] = []
    for number, (start, end) in enumerate(zip(starts, form.foot_breaks, strict=True), 1):
        longs = [i for i in range(start, end) if form.weights[i] == WEIGHT_LONG]
        if (rule.feet == "all" or number in rule.feet) and len(longs) > nth:
            permitted.append(longs[nth])
    # a misra never ends on the second half of a split long
    permitted = [i for i in permitted if i != len(form.weights) - 1]
    for choice in product((False, True), repeat=len(permitted)):
        chosen = {i for i, yes in zip(permitted, choice, strict=True) if yes}
        if not chosen:
            continue
        weights: list[int] = []
        breaks: list[int] = []
        feet = list(form.feet)
        for i, weight in enumerate(form.weights):
            weights.extend((WEIGHT_SHORT, WEIGHT_SHORT) if i in chosen else (weight,))
            if i + 1 in form.foot_breaks:
                breaks.append(len(weights))
        # Rename each split foot in place where a rukn has its shape; otherwise
        # (hindi =--) the feet regroup across the old breaks.
        shapes = {data.arkan[n].weights: data.arkan[n].roman for n in reversed(rule.renamed_as)}
        for number, (start, end) in enumerate(zip((0, *breaks), breaks, strict=False)):
            if any(starts[number] <= i < form.foot_breaks[number] for i in chosen):
                feet[number] = shapes.get(tuple(weights[start:end]), "")
        if not all(feet):
            named = _regroup(tuple(weights), [data.arkan[n] for n in rule.renamed_as], len(feet))
            if named is None:
                raise MeterDataError(f"meter {decl.slug}: cannot name the feet of {weights}")
            feet = [r.roman for r in named]
            breaks = list(accumulate(len(r.syllables) for r in named))
        yield replace(
            form,
            weights=tuple(weights),
            feet=tuple(feet),
            foot_breaks=tuple(breaks),
            shatr_break=breaks[decl.shatr_after - 1] if decl.shatr_after else None,
        )


def _rare_forms(
    data: MeterData, decl: MeterDecl, forms: tuple[MeterForm, ...]
) -> Iterator[MeterForm]:
    """The forms with one or more whole feet replaced by the rare rukn.

    The last foot stays, so that the line ends on its long, and three shorts
    never meet.
    """
    rule = decl.mora_equivalence
    if rule is None or rule.rarely is None:
        return
    rare = data.arkan[rule.rarely].weights
    arkan = [data.arkan[n] for n in rule.renamed_as]
    whole = forms[0]
    feet = [
        whole.weights[a:b]
        for a, b in zip((0, *whole.foot_breaks[:-1]), whole.foot_breaks, strict=True)
    ]
    for form in forms:
        # Splitting a long keeps the beats, so each old foot is found by its beats.
        parts, at = [], 0
        for foot in feet:
            start = at
            while sum(form.weights[start:at]) < sum(foot):
                at += 1
            parts.append(form.weights[start:at])
        places = [
            i for i, part in enumerate(parts[:-1]) if part == feet[i] and sum(part) == sum(rare)
        ]
        for choice in product((False, True), repeat=len(places)):
            chosen = {i for i, yes in zip(places, choice, strict=True) if yes}
            weights = sum((rare if i in chosen else p for i, p in enumerate(parts)), ())
            shorts = (WEIGHT_SHORT,) * 3
            if not chosen or any(weights[i : i + 3] == shorts for i in range(len(weights))):
                continue
            named = _regroup(weights, arkan, len(parts))
            if named is None:
                raise MeterDataError(f"meter {decl.slug}: cannot name the feet of {weights}")
            yield replace(
                form,
                weights=weights,
                feet=tuple(r.roman for r in named),
                foot_breaks=tuple(accumulate(len(r.syllables) for r in named)),
                legacy_ids=(),
            )


def _regroup(weights: tuple[int, ...], arkan: list[Rukn], count: int) -> list[Rukn] | None:
    """Cut ``weights`` into exactly ``count`` arkan, preferring earlier ones."""
    if count == 0:
        return [] if not weights else None
    for rukn in arkan:
        size = len(rukn.weights)
        if weights[:size] == rukn.weights:
            rest = _regroup(weights[size:], arkan, count - 1)
            if rest is not None:
                return [rukn, *rest]
    return None
