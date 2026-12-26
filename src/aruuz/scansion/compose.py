"""Composition root: wire the scansion stack from a data directory."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from aruuz.core import LicenseKind

from .corrections import load_rare_readings
from .engine import UrduScansionEngine
from .indic import Indic, load_indic
from .lexicon import SqliteLexicon
from .licenses import load_license_rules
from .matcher import TrieMeterMatcher
from .normalizer import UrduNormalizer
from .persian import Persian, load_persian
from .registry import YamlMeterRegistry
from .scanner import UrduWordScanner


@dataclass(frozen=True)
class ScansionStack:
    registry: YamlMeterRegistry
    lexicon: SqliteLexicon
    scanner: UrduWordScanner
    matcher: TrieMeterMatcher
    engine: UrduScansionEngine


def build_stack(data_dir: Path) -> ScansionStack:
    """Compile the meters and open the lexicon once; reuse the result."""
    registry = YamlMeterRegistry(data_dir)
    lexicon = SqliteLexicon(data_dir / "aruuz_nigar.db")
    rules = load_license_rules(data_dir)
    persian = Persian(load_persian(data_dir))
    indic = Indic(load_indic(data_dir))
    article = rules.get(LicenseKind.AL_PREFIX_ABSORPTION)
    scanner = UrduWordScanner(
        article.article if article else None, lexicon.spellings, persian, indic
    )
    listed = load_rare_readings(data_dir / "rare_readings.yaml")
    matcher = TrieMeterMatcher(registry, rules, listed, persian.homographs(lexicon))
    engine = UrduScansionEngine(UrduNormalizer(), scanner, lexicon, matcher)
    return ScansionStack(registry, lexicon, scanner, matcher, engine)
