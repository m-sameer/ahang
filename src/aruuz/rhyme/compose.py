"""Composition root of the qafiya engine."""

from __future__ import annotations

from pathlib import Path

from aruuz.scansion.lexicon import SqliteLexicon

from .data import load_qafiya_data
from .engine import UrduQafiyaEngine


def build_rhyme(data_dir: Path, lexicon: SqliteLexicon) -> UrduQafiyaEngine:
    return UrduQafiyaEngine(lexicon, lexicon.spellings, load_qafiya_data(data_dir))
