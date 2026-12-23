"""Core protocols (ports) for aruuz-nigar v2.

A *port* is a structural interface.  The core package defines these;
concrete engines implement them in later phases (``aruuz.scansion``,
``aruuz.rhyme``) and thin adapters in ``aruuz.adapters``.  The core never
imports an adapter, and adapters never bypass a port to reach engine
internals.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Protocol, runtime_checkable

from .models import (
    KafiyaResult,
    LexiconEntry,
    Meter,
    NormalizedLine,
    ScanResult,
    ScoringConfig,
    WordReading,
)


@runtime_checkable
class Normalizer(Protocol):
    """Raw RTL line → :class:`NormalizedLine` with exact raw-line spans."""

    def normalize(self, raw: str) -> NormalizedLine:
        """Clean and tokenize ``raw``; spans must index into ``raw``."""
        ...


@runtime_checkable
class Lexicon(Protocol):
    """Read-only word-scansion lookup (Phase 2: read-only SQLite)."""

    def lookup(self, surface: str) -> LexiconEntry | None:
        """Return the lexicon record for ``surface``, or ``None``."""
        ...

    def query_by_weights(self, weights: Sequence[int]) -> tuple[LexiconEntry, ...]:
        """Reverse vazn search: all words matching this compiled pattern.

        Used by the Phase 4 rhyme engine to enumerate candidate qafiya
        words with a given vazn.
        """
        ...


@runtime_checkable
class WordScanner(Protocol):
    """Assign compiled weight readings to every word of a line."""

    def read(
        self, line: NormalizedLine, lexicon: Lexicon
    ) -> tuple[WordReading, ...]:
        """One reading per word, in the same order as ``line.words``."""
        ...


@runtime_checkable
class MeterRegistry(Protocol):
    """Meters compiled from ``data/*.yaml`` into deterministic structures.

    Compilation (to a trie/WFST) happens once at startup; lookups are then
    pure and O(pattern length).
    """

    def meters(self) -> tuple[Meter, ...]:
        """All meters, in canonical order."""
        ...

    def by_slug(self, slug: str) -> Meter:
        """Look up a meter by its stable slug."""
        ...

    def by_legacy_id(self, legacy_id: int) -> tuple[Meter, ...]:
        """Look up meters by legacy id.

        Returns a *tuple* because several meters share one legacy id
        (e.g. all rubāʿī meters report ``-2``; duplicated names map to
        several ids).
        """
        ...


@runtime_checkable
class MeterMatcher(Protocol):
    """Match a line's readings against all meters; score; rank."""

    def match(
        self,
        line: NormalizedLine,
        readings: tuple[WordReading, ...],
        config: ScoringConfig,
    ) -> ScanResult:
        """Return the ranked :class:`ScanResult` (top-K, lineage, licenses)."""
        ...


@runtime_checkable
class KafiyaMatcher(Protocol):
    """Analyze a sequence of misras for kafiya (Phase 4).

    Must consume the same :class:`NormalizedLine` tokens + phonology as
    scansion (AGENTS.md invariant): each element of ``lines`` is one misra
    that should rhyme, the matla first.  The qafiya word is the one before
    the radif, or the final token if there is no radif.
    """

    def analyze(self, lines: Sequence[NormalizedLine]) -> KafiyaResult:
        """Return the kafiya anatomy + faults for the misras in ``lines``."""
        ...


@runtime_checkable
class ScansionEngine(Protocol):
    """Facade: normalize → read → match in one call."""

    def scan(self, raw: str, config: ScoringConfig) -> ScanResult:
        """Scan one raw line end-to-end."""
        ...

    def scan_lines(
        self, raw_lines: Sequence[str], config: ScoringConfig
    ) -> tuple[ScanResult, ...]:
        """Scan a whole poem/ghazal: one :class:`ScanResult` per line.

        The engine additionally resolves the poem-dominant bahr across
        the results (exposed to adapters per line's candidates/ranking).
        """
        ...
