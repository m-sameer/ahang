"""The qafiya test set (``qafiya.jsonl``): what each engine makes of it.

Radif, qafiya words and vowels of the set come from Pritchett's
transliteration.  The poets are masters, so a fault that an engine reports is
more often the engine's mistake than theirs.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from aruuz.core import KafiyaResult, QafiyaFaultKind

from .legacy import read_rows


@dataclass(frozen=True)
class QafiyaCase:
    poet: str
    ghazal: str
    lines: tuple[str, ...]
    radif: str
    qafiyas: tuple[str, ...]
    vowels: tuple[str, ...]  # "" where the transliteration shows no short one
    legacy: bool | None  # whether legacy accepts the ghazal


@dataclass(frozen=True)
class QafiyaMiss:
    case: QafiyaCase
    radif: str | None  # the engine's, where it is another one
    faults: tuple[tuple[QafiyaFaultKind, str], ...]


@dataclass(frozen=True)
class QafiyaFigures:
    ghazals: int
    radif: int
    accepted: int
    lines: int
    qafiyas: int
    vowels: int  # both know the vowel
    vowels_right: int
    both: int  # legacy has read them too
    both_accepted: int
    legacy_accepted: int
    faults: list[tuple[QafiyaFaultKind, int]]
    misses: tuple[QafiyaMiss, ...]


def load_qafiya_cases(path: Path, baseline: Path | None = None) -> tuple[QafiyaCase, ...]:
    """The set; no cases if the file is missing."""
    legacy = {r["key"]: bool(r["pass"]) for r in (read_rows(baseline) if baseline else ())}
    return tuple(
        QafiyaCase(
            *row["key"].split("|"),
            lines=tuple(row["lines"]),
            radif=row["radif"],
            qafiyas=tuple(row["qafiyas"]),
            vowels=tuple(row["vowels"]),
            legacy=legacy.get(row["key"]),
        )
        for row in read_rows(path)
    )


def score_qafiya(
    analyze: Callable[[Sequence[str]], KafiyaResult], cases: Sequence[QafiyaCase]
) -> QafiyaFigures:
    results = [analyze(case.lines) for case in cases]
    pairs = list(zip(cases, results, strict=True))
    vowels = [
        (case.vowels[word.line], word.vowel)
        for case, result in pairs
        for word in result.words
        if case.vowels[word.line] and word.vowel and word.surface == case.qafiyas[word.line]
    ]
    both = [(c, r) for c, r in pairs if c.legacy is not None]
    faults: Counter[QafiyaFaultKind] = Counter()
    for result in results:
        faults.update({f.kind for f in result.faults})
    right = [_radif(r) == c.radif for c, r in pairs]
    return QafiyaFigures(
        ghazals=len(cases),
        radif=sum(right),
        accepted=sum(r.is_valid for r in results),
        lines=sum(len(c.qafiyas) for c in cases),
        qafiyas=sum(
            a == b for c, r in pairs for a, b in zip(c.qafiyas, r.qafiyas, strict=True)
        ),
        vowels=len(vowels),
        vowels_right=sum(a == b for a, b in vowels),
        both=len(both),
        both_accepted=sum(r.is_valid for _, r in both),
        legacy_accepted=sum(bool(c.legacy) for c, _ in both),
        faults=faults.most_common(),
        misses=tuple(
            QafiyaMiss(
                c, None if same else (_radif(r) or ""), tuple((f.kind, f.detail) for f in r.faults)
            )
            for (c, r), same in zip(pairs, right, strict=True)
            if not same or not r.is_valid
        ),
    )


def _radif(result: KafiyaResult) -> str | None:
    return result.anatomy.radif if result.anatomy else None
