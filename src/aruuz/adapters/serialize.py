"""One JSON shape for scan results, shared by the API and the command line."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

from aruuz.core import LicenseKind, Meter, MeterCandidate, NormalizedLine, ScanResult

from .rhymes import PoemQafiya

if TYPE_CHECKING:  # bootstrap itself needs Terms
    from .bootstrap import Review


@dataclass(frozen=True)
class Terms:
    """Urdu names and weights for the feet and zihafat the engine reports."""

    rukn_names: Mapping[str, str]
    rukn_weights: Mapping[str, tuple[int, ...]]
    zihaf_names: Mapping[str, str]
    split_feet: Callable[
        [MeterCandidate, Mapping[str, tuple[int, ...]]], tuple[tuple[int, ...], ...]
    ]

    shikast_e_narawa: Callable[
        [MeterCandidate, Mapping[str, tuple[int, ...]]], int | None
    ]
    # By word, the letters of each of its weights and the licenses heard in them; one
    # piece for a word best left whole.
    syllables_of: Callable[
        [NormalizedLine, MeterCandidate],
        tuple[tuple[tuple[str, tuple[LicenseKind, ...]], ...], ...],
    ]

    def split_word(self, candidate: MeterCandidate) -> int | None:
        """Index of the word with shikast-e-narawa."""
        return self.shikast_e_narawa(candidate, self.rukn_weights)

    def feet_of(self, candidate: MeterCandidate) -> tuple[tuple[int, ...], ...]:
        """Weights foot by foot: the line's own on a match, else the meter's."""
        if candidate.divergences:
            return tuple(self.rukn_weights[name] for name in candidate.feet_found)
        return self.split_feet(candidate, self.rukn_weights)


def _feet(
    names: Sequence[str], weights: Sequence[tuple[int, ...]], terms: Terms
) -> list[dict[str, Any]]:
    return [
        {"roman": name, "urdu": terms.rukn_names[name], "weights": list(w)}
        for name, w in zip(names, weights, strict=True)
    ]


def meter_to_dict(meter: Meter, terms: Terms) -> dict[str, Any]:
    return {
        "slug": meter.slug,
        "name_urdu": meter.name_urdu,
        "name_roman": meter.name_roman,
        "category": meter.category.value,
        "legacy_id": meter.legacy_id,
        "feet": _feet(meter.feet, [terms.rukn_weights[f] for f in meter.feet], terms),
        "lineage": [
            {
                "zihaf": step.zihafat,
                "urdu": terms.zihaf_names[step.zihafat],
                "description": step.description,
            }
            for step in meter.lineage
        ],
    }


def _candidate(candidate: MeterCandidate, terms: Terms) -> dict[str, Any]:
    return {
        "rank": candidate.rank,
        "score": candidate.score,
        "exact": not candidate.divergences,
        "meter": meter_to_dict(candidate.meter, terms),
        "feet": _feet(candidate.feet_found, terms.feet_of(candidate), terms),
        "matched_feet": candidate.matched_feet,
        "total_feet": candidate.total_feet,
        "word_weights": [list(w) for w in candidate.word_weights],
        "licenses": [asdict(used) for used in candidate.licenses],
        "divergences": [asdict(d) for d in candidate.divergences],
        "breaks": [asdict(b) for b in candidate.breaks],
        "shikast_e_narawa": terms.split_word(candidate),
    }


def result_to_dict(result: ScanResult, terms: Terms) -> dict[str, Any]:
    """The whole result.  ``candidates[0]`` is the line's meter if ``matched``."""
    line = result.line
    return {
        "raw": line.raw,
        "text": line.text,
        "matched": result.dominant is not None,
        "ambiguous": result.is_ambiguous,
        "rivals": [meter_to_dict(m, terms) for m in result.rivals],
        "words": [
            {
                "text": word.surface,
                "raw": line.raw[word.span.start : word.span.end],
                "span": asdict(word.span),
                "readings": [list(w) for w in (reading.weights, *reading.alternatives)],
                "source": reading.source.value,
            }
            for word, reading in zip(line.words, result.readings, strict=True)
        ],
        "candidates": [_candidate(c, terms) for c in result.candidates],
        "departure": _candidate(result.departure, terms) if result.departure else None,
    }


def poem_to_dict(
    results: Sequence[ScanResult], meter: Meter | None, followed: Sequence[bool], terms: Terms
) -> dict[str, Any]:
    return {
        "meter": meter_to_dict(meter, terms) if meter else None,
        "lines": [
            {**result_to_dict(result, terms), "follows_poem": follows}
            for result, follows in zip(results, followed, strict=True)
        ],
    }


def qafiya_to_dict(found: PoemQafiya) -> dict[str, Any]:
    """Every group of rhyming lines.  ``lines`` are 0-based lines of the poem;
    line numbers inside ``result`` count within the group."""
    return {
        "form": found.form.value,
        "lines": list(found.lines),
        "groups": [
            {"lines": list(group.lines), "result": asdict(group.result)}
            for group in found.groups
        ],
    }


def islah_to_dict(review: Review, terms: Terms) -> dict[str, Any]:
    """Every line held against ``meter``, with repairs that bring it there."""
    return {
        "meter": meter_to_dict(review.meter, terms) if review.meter else None,
        "is_nearest": review.is_nearest,
        "repairable": review.repairable,
        "lines": [
            {
                **result_to_dict(line.result, terms),
                "fits": line.fits,
                "suggestions": [
                    {
                        "kind": s.kind.value,
                        "before": s.before,
                        "after": s.after,
                        "text": s.text,
                        "result": result_to_dict(s.result, terms),
                    }
                    for s in line.suggestions
                ],
            }
            for line in review.lines
        ],
    }
