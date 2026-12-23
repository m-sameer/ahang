"""Composition root: wire the scansion stack from a data directory."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from .engine import UrduScansionEngine
from .lexicon import SqliteLexicon
from .licenses import load_license_rules
from .matcher import TrieMeterMatcher
from .normalizer import UrduNormalizer
from .registry import YamlMeterRegistry
from .scanner import UrduWordScanner


@dataclass(frozen=True)
class ScansionStack:
    registry: YamlMeterRegistry
    lexicon: SqliteLexicon
    matcher: TrieMeterMatcher
    engine: UrduScansionEngine


def build_stack(data_dir: Path) -> ScansionStack:
    """Compile the meters and open the lexicon once; reuse the result."""
    registry = YamlMeterRegistry(data_dir)
    lexicon = SqliteLexicon(data_dir / "aruuz_nigar.db")
    matcher = TrieMeterMatcher(registry, load_license_rules(data_dir))
    engine = UrduScansionEngine(UrduNormalizer(), UrduWordScanner(), lexicon, matcher)
    return ScansionStack(registry, lexicon, matcher, engine)
