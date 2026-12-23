"""Taqti: what a finished scan says about feet and about the whole poem.

These read :class:`ScanResult` objects only.  They live here, not in the
adapters, because they rest on rules of prosody.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Mapping
from itertools import combinations

from aruuz.core import WEIGHT_SHORT, LicenseKind, Meter, MeterCandidate, MeterCategory, ScanResult


def split_feet(
    candidate: MeterCandidate, rukn_weights: Mapping[str, tuple[int, ...]]
) -> tuple[tuple[int, ...], ...]:
    """The line's weights, foot by foot; joined, they are the whole line.

    An extra short (sakin-e-zaid) at the shatr break or at the end of the line
    stays with the foot it follows.
    """
    line = tuple(w for word in candidate.word_weights for w in word)
    feet = [rukn_weights[name] for name in candidate.feet_found]
    meter = candidate.meter
    places = [len(feet) - 1]
    if meter.shatr_break in meter.foot_breaks:
        places.append(meter.foot_breaks.index(meter.shatr_break))
    extra = len(line) - sum(map(len, feet))
    for overlong in combinations(places, extra) if extra >= 0 else ():
        split = tuple(
            (*foot, WEIGHT_SHORT) if i in overlong else foot for i, foot in enumerate(feet)
        )
        if sum(split, ()) == line:
            return split
    raise ValueError(f"not an exact match of {meter.slug!r}")


def shikast_e_narawa(
    candidate: MeterCandidate, rukn_weights: Mapping[str, tuple[int, ...]]
) -> int | None:
    """The word, or the first word of an izafat phrase, that runs over the
    middle of a line made of two equal halves; ``None`` if nothing does.

    It counts only where the halves are heard: when their feet alternate
    (مفعول فاعلاتن، مفعول فاعلاتن).  It is a flaw, not a break of the meter.
    """
    feet, half = candidate.feet_found, len(candidate.feet_found) // 2
    halves = half > 1 and feet[:half] == feet[half:] and len(feet) == 2 * half
    if candidate.divergences or not halves or len(set(feet)) == 1:
        return None
    middle = sum(map(len, split_feet(candidate, rukn_weights)[:half]))
    linked = {u.word_index for u in candidate.licenses if u.kind is LicenseKind.IZAFAT}
    at = 0
    for index, weights in enumerate(candidate.word_weights):
        end = at + len(weights)
        if at < middle < end or (weights and end == middle and index in linked):
            return index
        at = end
    return None


def poem_meter(results: Iterable[ScanResult]) -> Meter | None:
    """The meter most lines of a poem follow, or ``None`` if none has one."""
    found = [r.dominant.meter for r in results if r.dominant is not None]
    if not found:
        return None
    slug, _ = Counter(m.slug for m in found).most_common(1)[0]
    return next(m for m in found if m.slug == slug)


def meter_family(meter: Meter) -> str:
    """What counts as one meter within a poem.

    The 24 rubāʿī patterns may be mixed freely, so they are one family.
    """
    return meter.category.value if meter.category is MeterCategory.RUBAI else meter.slug


def follows(result: ScanResult, meter: Meter) -> bool:
    """Whether a line is in the poem's meter."""
    best = result.dominant
    return best is not None and meter_family(best.meter) == meter_family(meter)
