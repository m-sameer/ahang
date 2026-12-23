"""Meter YAML: schema validation, lineage, and parity with LEGACY_SPEC §3-4."""

from __future__ import annotations

import re
import shutil
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
import yaml

from aruuz.core import MeterCategory, MeterRegistry, legacy_glyph_to_weight
from aruuz.scansion.meter_data import MeterDataError, load_meter_data
from aruuz.scansion.registry import YamlMeterRegistry

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
SPEC = (ROOT / "docs" / "LEGACY_SPEC.md").read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def registry() -> YamlMeterRegistry:
    return YamlMeterRegistry(DATA)


def spec_rows(start: str, end: str) -> list[list[str]]:
    section = SPEC[SPEC.index(start) : SPEC.index(end)]
    return [
        [c.strip().strip("`") for c in line.strip("|").split("|")]
        for line in section.splitlines()
        if re.match(r"\| \d+ \|", line)
    ]


def weights(code: str) -> tuple[int, ...]:
    return tuple(legacy_glyph_to_weight(g) for g in code if g not in "/+")


# --- parity with the legacy tables ------------------------------------------


def test_implements_the_port(registry: YamlMeterRegistry) -> None:
    assert isinstance(registry, MeterRegistry)


def test_arkan_match_the_spec() -> None:
    arkan = load_meter_data(DATA).arkan
    by_urdu = {r.urdu: r.weights for r in arkan.values()}
    rows = spec_rows("## 3. Arkan", "## 4. Meter inventory")
    assert len(rows) == 32
    # the two overlong rubāʿī endings are not in the legacy table
    assert set(arkan) - {r.slug for r in arkan.values() if r.urdu in {x[1] for x in rows}} == {
        "faul",
        "faa",
    }
    for _, urdu, code in rows:
        assert by_urdu[urdu] == weights(code), urdu
    assert sum(1 for r in arkan.values() if r.usul) == 8  # arkan-e-asli


def test_every_regular_meter_is_reachable_by_legacy_id(registry: YamlMeterRegistry) -> None:
    rows = spec_rows("### 4.1 Regular", "### 4.2 Rub")
    assert len(rows) == 130
    for ident, name, _roman, code, usage in rows:
        (meter,) = registry.by_legacy_id(int(ident))
        assert meter.category is MeterCategory.REGULAR
        assert meter.slug in {m.slug for m in registry.by_legacy_name(name)}
        forms = {i: f for f in registry.forms(meter.slug) for i in f.legacy_ids}
        form = forms[int(ident)]
        assert form.weights == weights(code), ident
        feet = re.split(r"[/+]", code)
        assert len(form.feet) == len(feet)
        breaks = [sum(map(len, feet[: i + 1])) for i in range(len(feet))]
        assert list(form.foot_breaks) == breaks
        shatr = len(weights(code.split("+")[0])) if "+" in code else None
        assert form.shatr_break == shatr
        if int(ident) not in range(90, 94):  # unified Khafīf: one usage flag for four ids
            assert meter.usage == int(usage)


def test_rubai_meters_cover_the_classical_24(registry: YamlMeterRegistry) -> None:
    rows = spec_rows("### 4.2 Rub", "### 4.3 Special")
    rubai = [m for m in registry.meters() if m.category is MeterCategory.RUBAI]
    legacy = {(r[1], weights(r[2])) for r in rows}
    patterns = {m.pattern for m in rubai}
    assert len(legacy) == 12
    assert len(rubai) == len(patterns) == 24
    assert legacy <= {(m.name_urdu, m.pattern) for m in rubai}
    # the other half are the same twelve with an overlong ending
    assert patterns == {p for _, p in legacy} | {(*p, 1) for _, p in legacy}


def test_overlong_rubai_patterns_have_their_own_meter(registry: YamlMeterRegistry) -> None:
    # Legacy reported them under the name of the pattern without the extra short.
    found = registry.by_legacy_name("ہزج مثمّن اخرب مقبوض ابتر (رباعی)")
    assert {m.slug for m in found} == {"rubai_akhrab_maqbuz_abtar", "rubai_akhrab_maqbuz_azall"}
    azall = registry.by_slug("rubai_akhrab_maqbuz_azall")
    assert azall.pattern == weights("==--=-=-====-")
    assert azall.feet[-1] == "fāʿ"
    assert [s.zihafat for s in azall.lineage] == ["kharb", "qabd", "zalal"]
    assert registry.by_slug("rubai_akhrab_makfuf_ahtam").feet[-1] == "faʿūl"


def test_special_meters_match_the_spec(registry: YamlMeterRegistry) -> None:
    rows = spec_rows("### 4.3 Special", "### 4.4 Duplicated")
    for k, name, _code in rows:
        found = [m for m in registry.by_legacy_id(-2 - int(k)) if m.name_urdu == name]
        assert len(found) == 1, name
        assert found[0].mora_equivalence


def test_legacy_minus_two_covers_rubai_and_one_hindi_meter(registry: YamlMeterRegistry) -> None:
    categories = [m.category for m in registry.by_legacy_id(-2)]  # C-13
    assert categories.count(MeterCategory.RUBAI) == 24
    assert categories.count(MeterCategory.HINDI) == 1


# --- slugs, lineage, unification --------------------------------------------


def test_slugs_are_unique_and_resolvable(registry: YamlMeterRegistry) -> None:
    slugs = [m.slug for m in registry.meters()]
    assert len(slugs) == len(set(slugs))
    assert all(registry.by_slug(s).slug == s for s in slugs)
    with pytest.raises(KeyError):
        registry.by_slug("nope")


def test_khafif_90_to_93_are_one_meter(registry: YamlMeterRegistry) -> None:
    slugs = {registry.by_legacy_id(i)[0].slug for i in range(90, 94)}
    assert slugs == {"khafif_musaddas_makhbun_mahzuf"}
    assert registry.by_slug("khafif_musaddas_makhbun_mahzuf").mora_equivalence


@pytest.mark.parametrize(
    ("slug", "ids", "codes"),
    [
        (
            "ramal_musamman_makhbun_mahzuf",
            (26, 27, 28, 29),
            ("=-==--==--==--=", "--==--==--==--=", "=-==--==--====", "--==--==--===="),
        ),
        (
            "ramal_musaddas_makhbun_mahzuf",
            (35, 36, 37, 38),
            ("=-==--==--=", "=-==--====", "--==--==--=", "--==--===="),
        ),
        (
            "mujtathth_musamman_makhbun_mahzuf",
            (72, 73, 74, 75),
            ("-=-=--==-=-=--=", "-=-====-=-=--=", "-=-=--==-=-===", "-=-====-=-==="),
        ),
        (
            "madid_musamman_makhbun",
            (100, 104),
            ("--==--=--==--=", "--==--=--===="),
        ),
    ],
)
def test_pairs_that_differ_like_khafif_are_one_meter(
    registry: YamlMeterRegistry, slug: str, ids: tuple[int, ...], codes: tuple[str, ...]
) -> None:
    assert {m.slug for i in ids for m in registry.by_legacy_id(i)} == {slug}
    assert registry.by_slug(slug).mora_equivalence
    assert {f.weights for f in registry.forms(slug)} == {weights(c) for c in codes}


def test_khafif_equivalence_is_limited_to_the_last_foot(registry: YamlMeterRegistry) -> None:
    accepted = {f.weights for f in registry.forms("khafif_musaddas_makhbun_mahzuf")}
    assert accepted == {
        weights(c) for c in ("=-==-=-=--=", "--==-=-=--=", "=-==-=-===", "--==-=-===")
    }


def test_split_feet_get_their_own_names(registry: YamlMeterRegistry) -> None:
    khafif = registry.forms("khafif_musaddas_makhbun_mahzuf")
    assert {f.feet[-1] for f in khafif if f.weights[-3:] == (1, 1, 2)} == {"faʿilun"}


def test_hindi_forms_are_named_with_the_mutaqarib_feet(registry: YamlMeterRegistry) -> None:
    forms = {f.weights: f for f in registry.forms("hindi_mutaqarib_murabba_mudaaf")}
    form = forms[weights("=--=--===")]
    assert form.feet == ("faʿlu", "faʿūlu", "faʿūlun", "faʿ")
    assert form.foot_breaks == (2, 5, 8, 9)


def test_lineage_names_the_zihafat(registry: YamlMeterRegistry) -> None:
    (akhrab,) = registry.by_legacy_id(7)  # ہزج مثمن اخرب مکفوف محذوف
    assert [s.zihafat for s in akhrab.lineage] == ["kharb", "kaff", "kaff", "hadhf"]
    (salim,) = registry.by_legacy_id(0)
    assert salim.lineage == ()
    assert akhrab.lineage[0].source_meter == "hazaj"


def test_compilation_is_deterministic() -> None:
    a, b = YamlMeterRegistry(DATA), YamlMeterRegistry(DATA)
    assert a.meters() == b.meters()
    assert a.trie_signature() == b.trie_signature()


# --- schema rejection -------------------------------------------------------


@pytest.fixture
def broken(tmp_path: Path) -> Callable[[str, Callable[[Any], None]], Path]:
    def make(name: str, change: Callable[[Any], None]) -> Path:
        target = tmp_path / "data"
        shutil.copytree(DATA, target, ignore=shutil.ignore_patterns("*.db"))
        doc = yaml.safe_load((target / name).read_text(encoding="utf-8"))
        change(doc)
        (target / name).write_text(yaml.safe_dump(doc, allow_unicode=True), encoding="utf-8")
        return target

    return make


def _duplicate_slug(doc: Any) -> None:
    doc["meters"][1]["slug"] = doc["meters"][0]["slug"]


def _unknown_rukn(doc: Any) -> None:
    doc["meters"][0]["feet"][0] = "faluda"


def _non_ascii_slug(doc: Any) -> None:
    doc["meters"][0]["slug"] = "ہزج"


def _wrong_lineage(doc: Any) -> None:
    meter = next(m for m in doc["meters"] if m["slug"] == "hazaj_musamman_mahzuf")
    meter["feet"][3]["via"] = ["kaff"]


def _undeclared_deviation(doc: Any) -> None:
    doc["meters"][0]["feet"][0] = "failun"  # hazaj foot changed without a zihaf


def _extra_key(doc: Any) -> None:
    doc["meters"][0]["wieght"] = "typo"


def _bad_syllable(doc: Any) -> None:
    doc["arkan"][0]["syllables"][0] = "medium"


def _usul_mismatch(doc: Any) -> None:
    rukn = next(r for r in doc["arkan"] if r.get("usul"))
    rukn["usul"] = [*rukn["usul"], "sabab_khafif"]


@pytest.mark.parametrize(
    ("name", "change", "message"),
    [
        ("buhur.yaml", _duplicate_slug, "duplicate slug"),
        ("buhur.yaml", _unknown_rukn, "faluda"),
        ("buhur.yaml", _non_ascii_slug, "slug"),
        ("buhur.yaml", _wrong_lineage, "kaff"),
        ("buhur.yaml", _undeclared_deviation, "zihaf"),
        ("buhur.yaml", _extra_key, "wieght"),
        ("arkan.yaml", _bad_syllable, "syllables"),
        ("arkan.yaml", _usul_mismatch, "usul"),
    ],
)
def test_bad_yaml_is_rejected(
    broken: Callable[[str, Callable[[Any], None]], Path],
    name: str,
    change: Callable[[Any], None],
    message: str,
) -> None:
    with pytest.raises(MeterDataError, match=message):
        load_meter_data(broken(name, change))
