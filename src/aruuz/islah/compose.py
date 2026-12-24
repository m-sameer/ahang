"""Composition root of the islah engine."""

from __future__ import annotations

from pathlib import Path

from aruuz.scansion.compose import ScansionStack
from aruuz.scansion.normalizer import UrduNormalizer

from .data import load_islah_data
from .engine import IslahEngine


def build_islah(data_dir: Path, stack: ScansionStack) -> IslahEngine:
    return IslahEngine(
        UrduNormalizer(),
        stack.scanner,
        stack.lexicon,
        stack.matcher,
        stack.registry,
        stack.engine,
        load_islah_data(data_dir),
    )
