"""Composition root: the only adapter module that imports the engine package."""

from __future__ import annotations

import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from aruuz.core import Meter, MeterRegistry, ScansionEngine, ScoringConfig
from aruuz.scansion.compose import build_stack
from aruuz.scansion.taqti import follows, meter_family, poem_meter, split_feet

from .serialize import Terms

__all__ = [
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


def default_data_dir() -> Path:
    """``$ARUUZ_DATA_DIR``, or ``data/`` of this checkout."""
    configured = os.environ.get(DATA_DIR_VARIABLE)
    return Path(configured) if configured else Path(__file__).resolve().parents[3] / "data"


def build_services(data_dir: Path) -> Services:
    stack = build_stack(data_dir)
    terms = Terms(
        rukn_names=stack.registry.rukn_names,
        rukn_weights=stack.registry.rukn_weights,
        zihaf_names=stack.registry.zihaf_names,
        split_feet=split_feet,
    )
    return Services(
        stack.engine, stack.registry, terms, ScoringConfig(), stack.registry.by_legacy_name
    )
