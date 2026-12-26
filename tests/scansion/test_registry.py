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
    by_urdu["فِعْل"] = arkan["falu"].weights  # respelled فَعْلُ, user review 2026-12-23
    rows = spec_rows("## 3. Arkan", "## 4. Meter inventory")
    assert len(rows) == 32
    # the line-final overlong feet are not in the legacy table
    assert len(arkan) == 36
    assert {"faul", "faa", "mafaeel", "failat"} <= set(arkan)
    for _, urdu, code in rows:
        assert by_urdu[urdu] == weights(code), urdu
    assert sum(1 for r in arkan.values() if r.usul) == 8  # arkan-e-asli


def test_every_regular_meter_is_reachable_by_legacy_id(registry: YamlMeterRegistry) -> None:
    rows = spec_rows("### 4.1 Regular", "### 4.2 Rub")
    assert len(rows) == 130
    for ident, name, _roman, code, usage in rows:
        if ident == "96":  # corrected on purpose, see test_legacy_table_mistakes
            continue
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
        if ident != "63":  # has a break that the legacy table lacks (C-32)
            assert form.shatr_break == shatr
        # a unified meter keeps the usage flag of its main form; Khafīf's was mixed
        # and id 31 gives way to its twin, see the test below
        if meter.legacy_id == int(ident) and int(ident) not in (31, 92):
            assert meter.usage == int(usage)


def test_mudari_wins_over_ramal_with_the_same_pattern(registry: YamlMeterRegistry) -> None:
    meters = {m.slug: m for m in registry.meters()}
    ramal = meters["ramal_musamman_mashkul_musakkan"]
    mudari = meters["mudari_musamman_akhrab"]
    assert ramal.pattern == mudari.pattern
    assert (ramal.usage, mudari.usage) == (0, 1)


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
            (100, 101, 102, 103, 104),
            ("--==--=--==--=", "--==--=--====", "--====--==--=", "===--=--==--=", "--==--====--="),
        ),
    ],
)
def test_pairs_that_differ_like_khafif_are_one_meter(
    registry: YamlMeterRegistry, slug: str, ids: tuple[int, ...], codes: tuple[str, ...]
) -> None:
    assert {m.slug for i in ids for m in registry.by_legacy_id(i)} == {slug}
    assert registry.by_slug(slug).mora_equivalence
    assert {f.weights for f in registry.forms(slug)} == {weights(c) for c in codes}


def test_legacy_table_mistakes_are_corrected(registry: YamlMeterRegistry) -> None:
    # C-18, user ruling 2026-12-23
    (tawil,) = registry.by_legacy_id(96)
    assert (tawil.name_urdu, tawil.pattern) == ("طویل مثمن سالم", weights("-==-===-==-==="))
    (ramal,) = registry.by_legacy_id(123)
    assert (ramal.slug, ramal.name_urdu) == ("ramal_murabba_mahzuf", "رمل مربع محذوف")
    assert ramal.pattern == weights("=-===-=")
    assert [s.zihafat for s in ramal.lineage] == ["hadhf"]
    # legacy output that says ہزج مربع محذوف may still mean either meter
    assert {m.legacy_id for m in registry.by_legacy_name("ہزج مربع محذوف")} == {16, 123}


@pytest.mark.parametrize(
    ("slug", "code"),
    [
        ("mutadarik_musamman_salim_mudaaf", "=-=" * 8),
        ("mutadarik_musamman_ahadhdh", "=-==-==-=="),
        ("mutaqarib_musaddas_maqbuz_aslam_mudaaf", "-=-==" * 3),
        ("rajaz_musamman_salim_mudaaf", "==-=" * 8),
        ("hazaj_musamman_ashtar_mudaaf", "=-=-===" * 4),
        ("hazaj_musamman_mahzuf_mudaaf", ("-===" * 3 + "-==") * 2),
        ("khafif_musaddas_makhbun_mahzuf_mudaaf", "=-==-=-===" * 2),
        ("ramal_musaddas_makhbun_mahzuf_mudaaf", "=-==--====" * 2),
        ("mutadarik_musamman_ahadhdh_mudaaf", "=-==-==-==" * 2),
        ("hindi_mutaqarib_chahardah_rukni", "==" * 7),
    ],
)
def test_meters_that_legacy_lacks(
    registry: YamlMeterRegistry, slug: str, code: str
) -> None:
    meter = registry.by_slug(slug)
    assert meter.pattern == weights(code)
    assert meter.legacy_id is None
    assert meter.usage == 0  # must not win ties against common meters


@pytest.mark.parametrize(
    ("slug", "ids"),
    [
        ("hazaj_musamman_akhrab_makfuf_mahzuf", (7, 8, 9, 10)),
        ("hazaj_musaddas_akhrab_maqbuz_mahzuf", (13, 14)),
        ("mudari_musamman_akhrab_makfuf_mahzuf", (64, 65)),
        ("mujtathth_musamman_makhbun", (68, 69, 70, 71)),
        ("mujtathth_musaddas_makhbun", (76, 77)),
    ],
)
def test_midline_taskin_variants_are_one_meter(
    registry: YamlMeterRegistry, slug: str, ids: tuple[int, ...]
) -> None:
    assert {m.slug for i in ids for m in registry.by_legacy_id(i)} == {slug}
    assert len(registry.forms(slug)) == len(ids)  # only the attested forms


@pytest.mark.parametrize(
    "slug", ["khafif_musaddas_makhbun_mahzuf", "ramal_musaddas_makhbun_mahzuf"]
)
def test_each_half_of_a_doubled_meter_varies_like_the_single(
    registry: YamlMeterRegistry, slug: str
) -> None:
    halves = {f.weights for f in registry.forms(slug)}
    doubled = registry.forms(f"{slug}_mudaaf")
    assert {f.weights for f in doubled} == {a + b for a in halves for b in halves}
    for form in doubled:  # the break moves with a split foot
        assert form.weights[: form.shatr_break] in halves


def test_ramal_makhbun_may_open_with_the_sound_foot(registry: YamlMeterRegistry) -> None:
    forms = {f.weights for f in registry.forms("ramal_musamman_makhbun")}
    assert forms == {weights("--==" * 4), weights("=-==" + "--==" * 3)}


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


@pytest.mark.parametrize(
    ("ident", "name", "zihaf"),
    [
        (55, "متدارک مربع مرفوع مضاعف", "raf"),
        (94, "خفیف مسدس سالم مخبون مجحوف", "jahf"),
        (95, "خفیف مسدس مخبون مجحوف", "jahf"),
        (104, "مدید مثمن مخبون", "taskin"),
        (119, "ہزج مثمن مقبوض مجبوب", "jabb"),
    ],
)
def test_names_and_lineage_after_the_user_review(
    registry: YamlMeterRegistry, ident: int, name: str, zihaf: str
) -> None:
    (meter,) = registry.by_legacy_id(ident)
    assert meter.name_urdu == name
    assert meter.lineage[-1].zihafat == zihaf


def test_zamzama_feet_have_a_lineage(registry: YamlMeterRegistry) -> None:
    zamzama = [m for m in registry.meters() if m.category is MeterCategory.ZAMZAMA]
    assert len(zamzama) == 3
    for meter in zamzama:
        steps = [s.zihafat for s in meter.lineage]
        assert steps == ["khabn", "taskin"] * len(meter.feet)


def test_midline_variants_are_derived_by_taskin_across_feet() -> None:
    data = load_meter_data(DATA)
    across = {
        ref.id: v.taskin_across for m in data.meters for v in m.variants for ref in v.legacy
    }
    assert {i: across[i] for i in (8, 9, 10, 65)} == {8: (1,), 9: (2,), 10: (3,), 65: (2,)}


def test_ahadhdh_is_derived_by_hadhadh(registry: YamlMeterRegistry) -> None:
    meter = registry.by_slug("mutadarik_musamman_ahadhdh")
    assert [s.zihafat for s in meter.lineage] == ["hadhadh"]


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


def _meter(doc: Any, slug: str) -> Any:
    return next(m for m in doc["meters"] if m["slug"] == slug)


def _taskin_without_two_shorts(doc: Any) -> None:
    # foot 1 (==-) and foot 2 (-==-) are not the feet this variant changes
    _meter(doc, "hazaj_musamman_akhrab_makfuf_mahzuf")["variants"][2]["taskin_across"] = [1]


def _kasf_off_its_foot(doc: Any) -> None:
    # مفاعیل from hazaj ends in a sabab, not in the watad-e-mafruq of مفعولاتُ
    _meter(doc, "hazaj_musamman_mahzuf")["feet"][3]["via"] = ["kaff", "kasf"]


def _bare_zamzama_foot(doc: Any) -> None:
    _meter(doc, "zamzama_mutadarik_musamman_mudaaf")["feet"][0] = "falun"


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
        ("buhur.yaml", _taskin_without_two_shorts, "taskin_across"),
        ("buhur.yaml", _kasf_off_its_foot, "kasf"),
        ("buhur.yaml", _bare_zamzama_foot, "zamzama"),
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
