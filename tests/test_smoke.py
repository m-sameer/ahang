"""Phase 1 contract tests for ``aruuz.core``.

These tests lock the Phase 1 invariants:

* core is pure (no framework/IO imports) — AGENTS.md architecture rule,
* every model is a frozen dataclass — contract,
* ``CharSpan`` fidelity + validation,
* compiled weight alphabet cross-reference,
* ``Meter`` structural invariants,
* ``ScoringConfig`` parity with the legacy preference table,
* ``ScanResult`` exposes meter lineage,
* protocols are structural (runtime-checkable).
"""

from __future__ import annotations

import dataclasses
import pkgutil
from importlib import import_module
from pathlib import Path

import pytest

from aruuz.core import models as m
from aruuz.core import protocols as p

FORBIDDEN_TOP_MODULES = frozenset(
    {
        "fastapi",
        "fastmcp",
        "typer",
        "jinja2",
        "sqlite3",
        "yaml",
        "os",
        "sys",
        "socket",
        "pickle",
        "requests",
        "json",
        "http",
        "urllib",
    }
)


def _core_files() -> list[Path]:
    root = Path(m.__file__).parent
    return sorted(root.glob("*.py"))


def test_core_has_no_forbidden_imports() -> None:
    offenders: list[str] = []
    for path in _core_files():
        for lineno, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            stripped = line.strip()
            if not (stripped.startswith("import ") or stripped.startswith("from ")):
                continue
            if stripped.startswith("from "):
                head = stripped.removeprefix("from ").strip().split()[0]
            else:
                head = stripped.removeprefix("import ").strip().split(",")[0].strip()
            top = head.split(".")[0]
            if top in FORBIDDEN_TOP_MODULES:
                offenders.append(f"{path.name}:{lineno}: {stripped}")
    assert not offenders, "forbidden import(s) in core:\n" + "\n".join(offenders)


def test_all_core_dataclasses_are_frozen() -> None:
    for name in dir(m):
        obj = getattr(m, name)
        if dataclasses.is_dataclass(obj) and isinstance(obj, type):
            # __dataclass_params__ is not in pyright's dataclass stubs
            params = obj.__dataclass_params__  # type: ignore[reportAttributeAccessIssue]
            assert params.frozen, f"{name} must be frozen"


def test_frozen_instance_rejects_mutation() -> None:
    span = m.CharSpan(0, 3)
    with pytest.raises(dataclasses.FrozenInstanceError):
        span.start = 5  # type: ignore[misc]


def test_char_span_validation() -> None:
    m.CharSpan(0, 0)  # empty span is legal (zero width)
    with pytest.raises(ValueError):
        m.CharSpan(3, 1)
    with pytest.raises(ValueError):
        m.CharSpan(-1, 2)


def test_span_fidelity_sample() -> None:
    raw = "دم اندھیرے میں گھٹ رہا ہے خمارؔ"
    khimar_at = raw.index("خمار")
    line = m.NormalizedLine(
        raw=raw,
        text=raw,
        words=(
            m.WordToken(surface="دم", span=m.CharSpan(0, 2)),
            # spans must point at the *raw* line: the ornate closing mark ؔ
            # follows the word and is not part of it
            m.WordToken(surface="خمار", span=m.CharSpan(khimar_at, khimar_at + 4)),
        ),
    )
    for tok in line.words:
        s = tok.span
        assert 0 <= s.start < s.end <= len(line.raw)
        assert line.raw[s.start : s.end] == tok.surface


def test_weight_alphabet_cross_reference() -> None:
    assert m.WEIGHT_SHORT == 1
    assert m.WEIGHT_LONG == 2
    assert m.WEIGHT_FLEX == 0
    for glyph, weight in ({"-": 1, "=": 2, "x": 0}).items():
        assert m.legacy_glyph_to_weight(glyph) == weight
        assert m.weight_to_legacy_glyph(weight) == glyph
    with pytest.raises(ValueError):
        m.legacy_glyph_to_weight("q")
    with pytest.raises(ValueError):
        m.weight_to_legacy_glyph(7)


def test_word_reading_validation() -> None:
    with pytest.raises(ValueError):
        m.WordReading(word_index=0, weights=(), source=m.ReadingSource.LEXICON)
    with pytest.raises(ValueError):
        m.WordReading(word_index=0, weights=(3,), source=m.ReadingSource.LEXICON)
    with pytest.raises(ValueError):
        m.WordReading(word_index=-1, weights=(1,), source=m.ReadingSource.LEXICON)


def _sample_meter() -> m.Meter:
    return m.Meter(
        slug="hazaj_musamman_salim",
        legacy_id=0,
        name_urdu="ہزج مثمن سالم",
        name_roman="Hazaj Musamman Sālim",
        feet=("mafāʿīlun",) * 4,
        pattern=(1, 2, 2, 2) * 4,  # legacy id 0: -===/-===/-===/-===
        foot_breaks=(4, 8, 12, 16),
        category=m.MeterCategory.REGULAR,
        lineage=(
            m.ZihafStep(zihafat="base", description="unmodified base meter", source_meter=None),
        ),
    )


def test_meter_invariants_ok() -> None:
    meter = _sample_meter()
    assert meter.lineage[0].zihafat == "base"
    assert len(meter.feet) == len(meter.foot_breaks)


def test_meter_invariants_violated() -> None:
    with pytest.raises(ValueError):
        m.Meter(
            slug="bad_slug",
            legacy_id=0,
            name_urdu="تست",
            name_roman="T",
            feet=("a", "b"),
            pattern=(1, 2),
            foot_breaks=(2,),  # len mismatch
            category=m.MeterCategory.REGULAR,
        )
    with pytest.raises(ValueError):
        m.Meter(
            slug="ہزج",  # non-ASCII slug is rejected (slugs are stable ASCII ids)
            legacy_id=0,
            name_urdu="تست",
            name_roman="T",
            feet=("a",),
            pattern=(1, 2),
            foot_breaks=(2,),
            category=m.MeterCategory.REGULAR,
        )
    with pytest.raises(ValueError):
        m.Meter(
            slug="bad_weight",
            legacy_id=0,
            name_urdu="تست",
            name_roman="T",
            feet=("a",),
            pattern=(1, 9),  # 9 is not a valid weight
            foot_breaks=(2,),
            category=m.MeterCategory.REGULAR,
        )
    with pytest.raises(ValueError):
        m.Meter(
            slug="bad_breaks",
            legacy_id=0,
            name_urdu="تست",
            name_roman="T",
            feet=("a", "b"),
            pattern=(1, 2),
            foot_breaks=(1, 1),  # not strictly increasing
            category=m.MeterCategory.REGULAR,
        )


def test_scoring_config_defaults() -> None:
    cfg = m.ScoringConfig()
    with pytest.raises(dataclasses.FrozenInstanceError):
        cfg.top_k = 5  # type: ignore[misc]
    # meter priors are EMPTY by default: the legacy table was keyed by
    # Urdu display names and some keys match no meter (LEGACY_SPEC §10,
    # caveat C-8); v2 priors must be slug-keyed and explicit.
    assert dict(cfg.meter_priors) == {}
    # License penalties: every kind present, 0.0 = legacy behavioral parity
    assert set(cfg.license_penalties) == set(m.LicenseKind)
    assert all(v == 0.0 for v in cfg.license_penalties.values())
    assert cfg.max_edit_distance == 8  # legacy error_param
    assert cfg.poem_regular_share == 0.75


def test_scan_result_exposes_lineage() -> None:
    meter = _sample_meter()
    token = m.WordToken(surface="تست", span=m.CharSpan(0, 3))
    line = m.NormalizedLine(raw="تست", text="تست", words=(token,))
    reading = m.WordReading(word_index=0, weights=(1, 2, 1), source=m.ReadingSource.LEXICON)
    lic = m.LicenseUsed(
        kind=m.LicenseKind.IZAFAT,
        word_index=0,
        span=m.CharSpan(1, 2),
        detail="izafat kasra absorbed",
    )
    cand = m.MeterCandidate(
        meter=meter,
        rank=1,
        score=4.0,
        feet_found=meter.feet,
        matched_feet=4,
        total_feet=4,
        divergences=(),
        licenses=(lic,),
    )
    result = m.ScanResult(line=line, readings=(reading,), dominant=cand, candidates=(cand,))
    assert result.meter_lineage() == meter.lineage
    assert result.meter_lineage(cand) == meter.lineage
    # ScanResult.licenses delegates to the dominant candidate
    assert result.licenses == (lic,)
    empty = m.ScanResult(line=line, readings=(), dominant=None, candidates=())
    assert empty.meter_lineage() == ()
    assert empty.licenses == ()


def test_kafiya_anatomy_models_huruf_e_qafiya() -> None:
    # The rawi is the harf-e-rawi: a single anchor LETTER, not a word.
    with pytest.raises(ValueError):
        m.QafiyaAnatomy()
    anat = m.QafiyaAnatomy(
        tasis="ā", dakhil="n", qaid="y", rawi="ح", vasl="e", radif="ہو"
    )
    assert anat.rawi == "ح"
    assert (anat.tasis, anat.dakhil, anat.ridf, anat.ridf_e_zaid, anat.qaid) == (
        "ā",
        "n",
        "",
        "",
        "y",
    )
    assert (anat.vasl, anat.khuruj, anat.mazid, anat.nairah) == ("e", "", "", "")
    fault = m.QafiyaFault(kind=m.QafiyaFaultKind.ITA, line_a=0, line_b=2, detail="ita differs")
    result = m.KafiyaResult(
        qafiyas=("چاہے", "دہے"),
        kind=m.KafiyaKind.MUQAYYAD,
        anatomy=anat,
        is_valid=True,
        faults=(fault,),
    )
    assert result.qafiyas[0] == "چاہے"
    assert result.faults[0].kind is m.QafiyaFaultKind.ITA
    assert set(m.QafiyaFaultKind) == {
        m.QafiyaFaultKind.ITA,
        m.QafiyaFaultKind.SINAD,
        m.QafiyaFaultKind.IQWA,
        m.QafiyaFaultKind.IKFA,
        m.QafiyaFaultKind.SHAYGAN,
        m.QafiyaFaultKind.GHULU,
    }
    assert set(m.KafiyaKind) == {m.KafiyaKind.MUQAYYAD, m.KafiyaKind.MUTLAQ}


def _dummy_normalizer() -> p.Normalizer:
    class _N:
        def normalize(self, raw: str) -> m.NormalizedLine:
            return m.NormalizedLine(raw=raw, text=raw, words=())

    return _N()


def test_protocols_are_structural() -> None:
    assert isinstance(_dummy_normalizer(), p.Normalizer)

    class _Bad:
        pass

    assert not isinstance(_Bad(), p.Normalizer)
    assert not isinstance(object(), p.MeterMatcher)


def test_all_core_modules_import() -> None:
    import aruuz.core as core

    for mod in pkgutil.iter_modules(core.__path__):
        import_module(f"aruuz.core.{mod.name}")
