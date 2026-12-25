"""Immutable core models for ahang.

These models are the *contract* of the project.  Every port and adapter
communicates exclusively through the shapes defined here.

Design rules (see ``AGENTS.md`` — Contract lock):

* Every model is a frozen dataclass (or a ``str`` enum / plain constant).
* No I/O, no framework imports, no mutable global state in this package.
* ``CharSpan`` is ``(start, end)`` of **code points into the raw input
  line** — the string the user actually typed, RTL included.  Normalized
  surfaces may differ from the raw slice (e.g. final hamza-ye → yeh +
  hamza-underline; alif + madd → alif-madd), but the span must always
  address the *raw* text.  # noqa: RUF002
* The compiled weight alphabet is the *runtime* representation of meters
  and word readings::

      1  (WEIGHT_SHORT)  short syllable
      2  (WEIGHT_LONG)   long syllable
      0  (WEIGHT_FLEX)   position valid as short or long

  The legacy spec alphabet (``=`` / ``-`` / ``x``) is a cross-reference
  only; see ``docs/LEGACY_SPEC.md`` §2.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import Final

# ---------------------------------------------------------------------------
# Compiled weight alphabet (runtime representation)
# ---------------------------------------------------------------------------

WEIGHT_SHORT: Final[int] = 1  # a short syllable
WEIGHT_LONG: Final[int] = 2  # a long syllable
WEIGHT_FLEX: Final[int] = 0  # a position valid as short or long

VALID_WEIGHTS: Final[frozenset[int]] = frozenset({WEIGHT_SHORT, WEIGHT_LONG, WEIGHT_FLEX})

_LEGACY_GLYPH_TO_WEIGHT: Final[Mapping[str, int]] = MappingProxyType(
    {"-": WEIGHT_SHORT, "=": WEIGHT_LONG, "x": WEIGHT_FLEX}
)
_LEGACY_WEIGHT_TO_GLYPH: Final[Mapping[int, str]] = MappingProxyType(
    {weight: glyph for glyph, weight in _LEGACY_GLYPH_TO_WEIGHT.items()}
)


def legacy_glyph_to_weight(glyph: str) -> int:
    """Map a legacy spec glyph (``=``, ``-``, ``x``) to a compiled weight."""
    try:
        return _LEGACY_GLYPH_TO_WEIGHT[glyph]
    except KeyError:
        raise ValueError(f"unknown legacy glyph: {glyph!r}") from None


def weight_to_legacy_glyph(weight: int) -> str:
    """Map a compiled weight back to its legacy spec glyph."""
    try:
        return _LEGACY_WEIGHT_TO_GLYPH[weight]
    except KeyError:
        raise ValueError(f"unknown compiled weight: {weight!r}") from None


# ---------------------------------------------------------------------------
# Text / normalization
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class CharSpan:
    """A ``[start, end)`` slice of *code points* into the raw input line."""

    start: int
    end: int

    def __post_init__(self) -> None:
        if self.start < 0 or self.end < self.start:
            raise ValueError(f"invalid char span: start={self.start} end={self.end}")

    @property
    def length(self) -> int:
        return self.end - self.start


@dataclass(frozen=True)
class RawLine:
    """A single raw line (misra) exactly as the user supplied it (RTL)."""

    text: str
    source: str = ""  # provenance tag (corpus id, file, ...), optional


@dataclass(frozen=True)
class WordToken:
    """One lexical word after normalization.

    ``span`` addresses the *raw* line (see module docstring); ``surface``
    is the normalized form and may differ from ``raw[span]``.
    """

    surface: str
    span: CharSpan
    has_diacritics: bool = False


@dataclass(frozen=True)
class NormalizedLine:
    """Output of the ``Normalizer`` port.

    * ``raw``  — the exact input line (kept for span fidelity).
    * ``text`` — the normalized line surface (punctuation/zero-width
      characters removed, character forms canonicalized).
    * ``words`` — word tokens, in reading order, with raw-line spans.
    """

    raw: str
    text: str
    words: tuple[WordToken, ...]


# ---------------------------------------------------------------------------
# Word readings (compiled scansion per word)
# ---------------------------------------------------------------------------


class ReadingSource(StrEnum):
    """How a word reading was produced (provenance, for audit)."""

    LEXICON = "lexicon"
    HEURISTIC = "heuristic"
    COMPOUND_SPLIT = "compound_split"
    FUZZY = "fuzzy"
    OLD_SPELLING = "old_spelling"  # through its modern spelling: صداے, صدائے
    IZAFAT_FORM = "izafat_form"  # a lexicon word with ئے added: تمنائے
    HALF_SPACE = "half_space"  # by the parts a written half-space cuts it into
    MARKS = "marks"  # a lexicon word whose written marks overrule the lexicon


@dataclass(frozen=True)
class WordReading:
    """Compiled weight reading(s) for one word of a line."""

    word_index: int
    weights: tuple[int, ...]  # primary reading
    source: ReadingSource
    alternatives: tuple[tuple[int, ...], ...] = ()  # extra readings, primary first

    def __post_init__(self) -> None:
        if self.word_index < 0:
            raise ValueError(f"word_index must be >= 0, got {self.word_index}")
        if not self.weights:
            raise ValueError("a reading must have at least one weight")
        for w in self.weights:
            if w not in VALID_WEIGHTS:
                raise ValueError(f"invalid compiled weight: {w}")
        for alt in self.alternatives:
            if not alt:
                raise ValueError("alternatives must be non-empty readings")
            for w in alt:
                if w not in VALID_WEIGHTS:
                    raise ValueError(f"invalid compiled weight {w} in alternatives")


# ---------------------------------------------------------------------------
# Meters
# ---------------------------------------------------------------------------


class MeterCategory(StrEnum):
    REGULAR = "regular"  # the 130 classical buhur (legacy 0..129)
    # The classical rubāʿī awzān: 24 total (12 akhram + 12 akhrab).
    # The legacy engine ships 12 of them, all reported as id -2.
    RUBAI = "rubai"
    HINDI = "hindi"  # bahr-e-hindi (special 0..7)
    ZAMZAMA = "zamzama"  # bahr-e-zamzama (special 8..10)


@dataclass(frozen=True)
class ZihafStep:
    """One step in a meter's zihafat lineage (provenance)."""

    zihafat: str  # classical term, romanized, e.g. "mahzuf"
    description: str  # one-line English gloss
    source_meter: str | None = None  # slug of the parent meter, if derived


@dataclass(frozen=True)
class Meter:
    """A meter compiled from its declaration (Phase 2: ``data/*.yaml``).

    * ``pattern`` is the flat compiled weight sequence (1/2, 0 for flex).
    * ``foot_breaks[i]`` is the index in ``pattern`` at which foot ``i``
      ends; ``feet[i]`` is that foot's name (transliterated ark, e.g.
      ``"faʿūlun"``).  Invariant: ``len(feet) == len(foot_breaks)``.
    * ``shatr_break`` is the index in ``pattern`` at which the first
      shatr (hemistich) ends, or ``None`` when the meter is one shatr.
    * ``legacy_id`` mirrors the legacy index convention: 0..129 regular,
      ``-2`` for all rubāʿī, ``-2 - k`` for special meter ``k``;
      ``None`` when the meter has no legacy counterpart.
    * ``mora_equivalence`` — when True, the matcher may treat one long
      (2) as equivalent to two shorts (1, 1): the classical taskin-e-awsat
      equivalence used by bahr-e-hindi and bahr-e-zamzama.
    """

    slug: str  # stable ASCII id, e.g. "ramal_musanna_mahzuf"
    name_urdu: str
    name_roman: str
    feet: tuple[str, ...]
    pattern: tuple[int, ...]
    foot_breaks: tuple[int, ...]
    category: MeterCategory
    legacy_id: int | None = None
    lineage: tuple[ZihafStep, ...] = ()
    shatr_break: int | None = None
    usage: int = 1  # legacy USAGE flag (0/1, "commonly attested")
    mora_equivalence: bool = False

    def __post_init__(self) -> None:
        if not self.slug or not self.slug.isascii():
            raise ValueError(f"slug must be non-empty ASCII: {self.slug!r}")
        if len(self.feet) != len(self.foot_breaks):
            raise ValueError(
                f"feet/foot_breaks mismatch for {self.slug!r}: "
                f"{len(self.feet)} vs {len(self.foot_breaks)}"
            )
        if not self.pattern:
            raise ValueError(f"pattern must be non-empty for {self.slug!r}")
        for w in self.pattern:
            if w not in VALID_WEIGHTS:
                raise ValueError(f"invalid compiled weight {w} in {self.slug!r}")
        prev = 0
        for i, b in enumerate(self.foot_breaks):
            if not (prev < b <= len(self.pattern)):
                raise ValueError(
                    f"foot_breaks[{i}]={b} out of range for {self.slug!r} "
                    f"(pattern length {len(self.pattern)})"
                )
            prev = b
        if self.shatr_break is not None and not 0 <= self.shatr_break <= len(self.pattern):
            raise ValueError(f"shatr_break out of range for {self.slug!r}")


@dataclass(frozen=True)
class LexiconEntry:
    """Read-only lexicon record for one word (Phase 2: SQLite)."""

    surface: str
    muarrab: str  # diacritic-marked form
    readings: tuple[tuple[int, ...], ...]  # primary reading first
    language: str = ""
    is_plural: bool = False
    is_varied: bool = False

    def __post_init__(self) -> None:
        if not self.readings:
            raise ValueError(f"lexicon entry {self.surface!r} needs >= 1 reading")
        for r in self.readings:
            if not r:
                raise ValueError(f"empty reading in lexicon entry {self.surface!r}")
            for w in r:
                if w not in VALID_WEIGHTS:
                    raise ValueError(f"invalid compiled weight {w} in {self.surface!r}")


# ---------------------------------------------------------------------------
# Matching results
# ---------------------------------------------------------------------------


class DivergenceKind(StrEnum):
    SYLLABLE_MISMATCH = "syllable-mismatch"  # different weight at a position
    EXTRA_SYLLABLE = "extra-syllable"  # line has more syllables than the meter
    MISSING_SYLLABLE = "missing-syllable"  # line has fewer syllables than the meter
    FOOT_MISMATCH = "foot-mismatch"  # foot boundary/name disagreement


@dataclass(frozen=True)
class Divergence:
    """Exact localization of where a line departs from a meter."""

    kind: DivergenceKind
    position: int  # index into the line's compiled weight sequence
    expected: int  # weight the meter requires (WEIGHT_*)
    actual: int  # weight the line has (WEIGHT_*)
    word_index: int = -1  # -1 when not attributable to a word
    note: str = ""


@dataclass(frozen=True)
class Break:
    """A place where one change would bring a line into a meter."""

    first: int  # index of the first word; for a gap, of the word after it
    words: int  # 0: a word is missing here; else how many neighbours are at fault

    def __post_init__(self) -> None:
        if self.first < 0 or self.words < 0:
            raise ValueError(f"Invalid break: first {self.first}, words {self.words}")


class LicenseKind(StrEnum):
    """Classical licenses (rukhṣat / zarurat-e-sheri) the engine may apply to a line."""

    ISQAT_E_HARF = "isqat-e-harf"  # elision of a letter
    HE_E_MUKHTAFI = "he-e-mukhtafi"  # hidden he (ـه omitted in pronunciation)
    WAU_E_MA_DULA = "waw-e-ma-dula"  # elided waw
    WAW_E_ATF = "waw-e-atf"  # و conjunction (legacy "Ataf" rule)
    IZAFAT = "izafat"  # izafat kasra realized/absorbed in scansion
    NUN_E_GHUNNA = "nun-e-ghunna"  # ghunna treatment of noon
    AL_PREFIX_ABSORPTION = "al-prefix-absorption"  # ال joining (legacy "Al" rule)
    WORD_GRAFTING = "word-grafting"  # word grafting / وصال الف (legacy "Grafting")
    FINAL_VOWEL_WEAKENING = "final-vowel-weakening"  # final-vowel weakening rule
    NASAL_CODA_SPLIT = "nasal-coda-split"  # nasal+stop word split (legacy preprocessing)
    ISHBA = "ishba"  # full (lengthened) realization of a short vowel
    TASHDID = "tashdid"  # consonant gemination realized in scansion


@dataclass(frozen=True)
class LicenseUsed:
    """One license applied during scansion, with exact location."""

    kind: LicenseKind
    word_index: int
    span: CharSpan
    detail: str = ""


@dataclass(frozen=True)
class MeterCandidate:
    """A ranked meter hypothesis for one line.

    ``licenses`` are the licenses applied *for this candidate* —
    different candidates may require different licenses.

    ``word_weights[i]`` is the weights ``line.words[i]`` has in this
    candidate: only WEIGHT_SHORT and WEIGHT_LONG, and empty for a word whose
    syllables all went to a neighbour.  Joined, they are the whole line.

    ``breaks`` are all the places, equally likely, where one change would mend the
    line, in its order; ``divergences`` show the last.  Empty if the line fits, or
    has more than one fault.  A gap at the end has ``first == len(line.words)``.
    """

    meter: Meter
    rank: int  # 1-based position in the top-K list
    score: float
    feet_found: tuple[str, ...]  # the line's feet as read
    matched_feet: int
    total_feet: int
    divergences: tuple[Divergence, ...] = ()
    licenses: tuple[LicenseUsed, ...] = ()
    word_weights: tuple[tuple[int, ...], ...] = ()
    breaks: tuple[Break, ...] = ()


@dataclass(frozen=True)
class ScanResult:
    """Full scansion output for one line.

    Invariants guaranteed by the engine:

    * ``dominant`` is ``candidates[0]`` when a match exists, else ``None``.
    * ``candidates`` is ranked, at most ``ScoringConfig.top_k`` entries.
    * ``readings[i]`` belongs to ``line.words[i]``.
    * Each candidate's ``licenses`` records every license applied for
      that candidate, with exact spans; ``ScanResult.licenses``
      delegates to the dominant candidate.
    * ``rivals`` are the other classical meters the line fits as well as the
      dominant one: each fits at least as many lines of the poem, with other
      weights.  They need not be among the top-K ``candidates``.
    * ``departure`` is where a line that has a ``dominant`` meter leaves its
      poem's, if that is another.  A line without one is held against the poem's
      meter in ``candidates[0]``.
    """

    line: NormalizedLine
    readings: tuple[WordReading, ...]
    dominant: MeterCandidate | None
    candidates: tuple[MeterCandidate, ...]
    rivals: tuple[Meter, ...] = ()
    departure: MeterCandidate | None = None

    @property
    def is_ambiguous(self) -> bool:
        """Whether nothing in the line or its poem decides on the dominant meter."""
        return bool(self.rivals)

    @property
    def licenses(self) -> tuple[LicenseUsed, ...]:
        """Licenses applied for the dominant candidate (empty if none)."""
        return self.dominant.licenses if self.dominant is not None else ()

    def meter_lineage(
        self, candidate: MeterCandidate | None = None
    ) -> tuple[ZihafStep, ...]:
        """Zihafat provenance of ``candidate`` (default: the dominant meter)."""
        if candidate is None:
            candidate = self.dominant
        if candidate is None and self.candidates:
            candidate = self.candidates[0]
        if candidate is None:
            return ()
        return candidate.meter.lineage


# ---------------------------------------------------------------------------
# Qafiya (rhyme)
# ---------------------------------------------------------------------------


class KafiyaKind(StrEnum):
    """Classical kinds of qafiya, defined by the rawi's vowel (not by the radif).

    * MUQAYYAD (مقید) — the rawi is sakin (carries no vowel).
    * MUTLAQ (مطلق) — the rawi is mutaharrik (carries a vowel).
    """

    MUQAYYAD = "muqayyad"
    MUTLAQ = "mutlaq"


class QafiyaFaultKind(StrEnum):
    """Inter-couplet qafiya faults (uyūb-e-qafiya).

    A fault is *not* a letter slot: it is a divergence between couplets
    in a letter that should be invariant across the poem's qafiya.

    * ITA — the matla rhymes only by repeating a suffix (درد مند / حاجت مند).
    * SHAYGAN — ita with a plural ending (مردان / زنان).
    * SINAD — the ridf or the qaid differs (نار / نور, صبر / قہر), or the
      vowel before it (جَست / جُست).
    * IQWA — the vowel on a mutaharrik rawi differs (قلمِ / المُ).
    * IKFA — the rawi itself differs (کتاب / آپ).
    * GHULU — the rawi is sakin in one line and mutaharrik in another.
    """

    ITA = "ita"
    SINAD = "sinad"
    IQWA = "iqwa"
    IKFA = "ikfa"
    SHAYGAN = "shaygan"
    GHULU = "ghulu"


class QafiyaNoteKind(StrEnum):
    """What a reader should know about a qafiya that is not a fault here."""

    SAME_SOUND = "same-sound"  # another letter with the rawi's sound (strictly ikfa)
    MAMULA = "mamula"  # the radif is part of the qafiya word (کھسکا with radif کا)
    REPEATED = "repeated"  # the qafiya word occurs in an earlier line
    RADIF_MISSING = "radif-missing"  # the line does not end in the radif
    VOWEL_UNKNOWN = "vowel-unknown"  # the short vowel before the rawi is not on record


@dataclass(frozen=True)
class QafiyaFault:
    """One detected uyūb-e-qafiya between two misras (0-based indices)."""

    kind: QafiyaFaultKind
    line_a: int = -1
    line_b: int = -1
    detail: str = ""


@dataclass(frozen=True)
class QafiyaNote:
    """One remark about the qafiya of a misra (0-based index)."""

    kind: QafiyaNoteKind
    line: int
    detail: str = ""


@dataclass(frozen=True)
class QafiyaAnatomy:
    """The 9 huruf-e-qafiya (letters of the qafiya) + radif.

    Grouped relative to the **harf-e-rawi** — the single anchor
    *letter* of the qafiya (the rawi is a letter, not a word):

    * pre-rawi (toward the head of the word): ``tasis``, ``dakhil``,
      ``ridf``, ``ridf_e_zaid``, ``qaid``
    * core: ``rawi`` (harf-e-rawi)
    * post-rawi (toward the tail of the word): ``vasl``, ``khuruj``,
      ``mazid``, ``nairah``
    * ``radif`` — the refrain following the qafiya word (may be empty)

    Slots may be empty strings when the qafiya word is too short to
    carry them.  See the ``urdu-aruz-prosody`` skill,
    ``references/qafiya_rules.md``.
    """

    tasis: str = ""
    dakhil: str = ""
    ridf: str = ""
    ridf_e_zaid: str = ""
    qaid: str = ""
    rawi: str = ""  # harf-e-rawi — the anchor LETTER (required in practice)
    vasl: str = ""
    khuruj: str = ""
    mazid: str = ""
    nairah: str = ""
    radif: str = ""

    def __post_init__(self) -> None:
        if not self.rawi:
            raise ValueError("QafiyaAnatomy.rawi (harf-e-rawi) must be non-empty")


@dataclass(frozen=True)
class QafiyaWord:
    """The qafiya of one misra; both spans index into that misra's raw text."""

    line: int  # 0-based, among the misras analyzed
    surface: str
    span: CharSpan  # without the radif, even where that is part of the word
    radif_span: CharSpan | None  # None if the misra has no radif
    anatomy: QafiyaAnatomy
    vowel: str = ""  # mark of the short vowel before the rawi; "" if there is none on record


@dataclass(frozen=True)
class KafiyaResult:
    """Result of analyzing a sequence of misras for kafiya.

    ``qafiyas`` are the qafiya words (one per misra; "" where the radif is
    missing); ``words`` places them in the text; ``anatomy`` describes the
    shared letter structure relative to the harf-e-rawi; ``faults`` lists
    inter-couplet uyūb-e-qafiya and ``notes`` what is worth knowing but no
    fault.  ``kind`` and ``anatomy`` are None if the misras have no qafiya.
    """

    qafiyas: tuple[str, ...]
    kind: KafiyaKind | None
    anatomy: QafiyaAnatomy | None  # anatomy of the shared cluster
    is_valid: bool
    diagnostics: tuple[str, ...] = ()
    faults: tuple[QafiyaFault, ...] = ()
    words: tuple[QafiyaWord, ...] = ()
    notes: tuple[QafiyaNote, ...] = ()


# ---------------------------------------------------------------------------
# Scoring configuration — every tunable lives here (contract invariant 2)
# ---------------------------------------------------------------------------

def _default_license_penalties() -> Mapping[LicenseKind, float]:
    # 0.0 = behavioral parity with the legacy engine (licenses are applied
    # as pre-matching transformations, not costed).  Nonzero values are a
    # v2 policy choice and must be explicit in ScoringConfig.
    return MappingProxyType(dict.fromkeys(LicenseKind, 0.0))


def _default_meter_priors() -> Mapping[str, float]:
    # Deliberately EMPTY: the legacy METER_PREFERENCE table was keyed by
    # Urdu display names and some keys match no meter (LEGACY_SPEC §10,
    # caveat C-8).  Idiomatic preference is a v2 policy decision and,
    # when enabled, must be keyed strictly by ASCII ``Meter.slug``.
    return MappingProxyType({})


@dataclass(frozen=True)
class ScoringConfig:
    """Every tunable weight/penalty in the engine lives here.

    The matcher must contain no other magic numbers and no
    word/sher-specific adjustments (AGENTS.md invariant 2).  Defaults
    mirror the legacy engine (LEGACY_SPEC §10).
    """

    top_k: int = 3
    max_edit_distance: int = 8  # legacy ``error_param``
    mismatch_cost: float = 1.0
    extra_syllable_cost: float = 1.0
    missing_syllable_cost: float = 1.0
    ordered_foot_match_weight: float = 1.0
    shatr_break_weight: float = 0.0
    attested_bonus: float = 0.0  # bonus for meters with legacy usage == 1
    license_penalties: Mapping[LicenseKind, float] = field(
        default_factory=_default_license_penalties
    )
    # Idiomatic tie-break priors, keyed strictly by ASCII ``Meter.slug``.
    # Empty by default (see caveat C-8); set explicitly to enable.
    meter_priors: Mapping[str, float] = field(default_factory=_default_meter_priors)
    # A classical meter that fits at least this share of a poem's scanned lines
    # is the poem's meter, even if a free-count one (hindi, zamzama) fits more.
    poem_regular_share: float = 0.75
