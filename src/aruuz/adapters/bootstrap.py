"""Composition root: the only adapter module that imports the engine package."""

from __future__ import annotations

import os
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from aruuz.core import KafiyaResult, Meter, MeterRegistry, ScansionEngine, ScoringConfig
from aruuz.islah.compose import build_islah
from aruuz.islah.engine import LineReview, Review
from aruuz.rhyme.compose import build_rhyme
from aruuz.rhyme.engine import TAWJIH, RhymeGroup
from aruuz.rhyme.sauti import LineQafiya, MismatchKind, QafiyaPolicy, QafiyaStatus
from aruuz.rhyme.scheme import Form
from aruuz.scansion.compose import build_stack
from aruuz.scansion.normalizer import UrduNormalizer
from aruuz.scansion.spoken import syllables_of
from aruuz.scansion.taqti import (
    follows,
    meter_family,
    poem_meter,
    shikast_e_narawa,
    split_feet,
)

from .serialize import Terms

__all__ = [
    "TAWJIH",
    "Form",
    "LineQafiya",
    "LineReview",
    "MismatchKind",
    "QafiyaPolicy",
    "QafiyaStatus",
    "Review",
    "RhymeGroup",
    "Services",
    "build_services",
    "default_data_dir",
    "follows",
    "meter_family",
    "poem_meter",
]

DATA_DIR_VARIABLE = "ARUUZ_DATA_DIR"


@dataclass(frozen=True)
class Services:
    """Everything an adapter needs; built once and shared."""

    engine: ScansionEngine
    registry: MeterRegistry
    terms: Terms
    config: ScoringConfig
    legacy_meters: Callable[[str], tuple[Meter, ...]]  # by the name legacy used
    qafiya: Callable[[Sequence[str], Form], tuple[RhymeGroup, ...]]
    qafiya_of_lines: Callable[[Sequence[str]], KafiyaResult]  # all of which should rhyme
    # How each line rhymes, by letter and by sound.
    qafiya_status: Callable[[Sequence[str], Form, QafiyaPolicy], tuple[LineQafiya, ...]]
    # In a meter, by slug, or the poem's own; with repairs or without.
    islah: Callable[[Sequence[str], str | None, bool], Review]


def default_data_dir() -> Path:
    """``$ARUUZ_DATA_DIR``, or the data in the package, or ``data/`` of this checkout."""
    configured = os.environ.get(DATA_DIR_VARIABLE)
    if configured:
        return Path(configured)
    here = Path(__file__).resolve()
    packaged = here.parents[1] / "data"
    return packaged if packaged.is_dir() else here.parents[3] / "data"


def build_services(data_dir: Path) -> Services:
    stack = build_stack(data_dir)
    terms = Terms(
        rukn_names=stack.registry.rukn_names,
        rukn_weights=stack.registry.rukn_weights,
        zihaf_names=stack.registry.zihaf_names,
        split_feet=split_feet,
        shikast_e_narawa=shikast_e_narawa,
        syllables_of=syllables_of,
    )
    rhyme, normalizer = build_rhyme(data_dir, stack.lexicon), UrduNormalizer()

    def qafiya(lines: Sequence[str], form: Form) -> tuple[RhymeGroup, ...]:
        return rhyme.analyze_poem([normalizer.normalize(line) for line in lines], form)

    def qafiya_of_lines(lines: Sequence[str]) -> KafiyaResult:
        return rhyme.analyze([normalizer.normalize(line) for line in lines])

    def qafiya_status(
        lines: Sequence[str], form: Form, policy: QafiyaPolicy
    ) -> tuple[LineQafiya, ...]:
        return rhyme.judge_poem([normalizer.normalize(line) for line in lines], form, policy)

    config, repairer = ScoringConfig(), build_islah(data_dir, stack)

    def islah(lines: Sequence[str], slug: str | None, suggest: bool) -> Review:
        return repairer.review(lines, config, slug, suggest)

    return Services(
        stack.engine,
        stack.registry,
        terms,
        config,
        stack.registry.by_legacy_name,
        qafiya,
        qafiya_of_lines,
        qafiya_status,
        islah,
    )
