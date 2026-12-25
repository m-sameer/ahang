"""The home page teaches only what the engine and its data hold."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml
from starlette.testclient import TestClient

from aruuz.adapters.bootstrap import Form, Services
from aruuz.adapters.golden import GoldenLine
from aruuz.adapters.rhymes import find_qafiya
from aruuz.adapters.web import guide
from aruuz.core import QafiyaFaultKind

DATA = Path(__file__).resolve().parents[2] / "data"


def test_the_eight_feet_are_built_as_the_data_says(services: Services) -> None:
    rows = yaml.safe_load((DATA / "arkan.yaml").read_text(encoding="utf-8"))["arkan"]
    original = {row["roman"]: tuple(row["usul"]) for row in rows if "usul" in row}
    eight = {k: v for k, v in original.items() if k in guide.ARKAN}
    assert len(guide.ARKAN) == 8
    assert {k: tuple(unit for _, unit in v) for k, v in guide.ARKAN.items()} == eight
    for rukn, parts in guide.ARKAN.items():
        weights = tuple(w for _, unit in parts for w in guide.UNITS[unit].weights)
        assert weights == services.terms.rukn_weights[rukn]


def test_a_ring_read_from_another_place_gives_the_foot_it_names(services: Services) -> None:
    rows = yaml.safe_load((DATA / "buhur.yaml").read_text(encoding="utf-8"))["buhur"]
    arkan = yaml.safe_load((DATA / "arkan.yaml").read_text(encoding="utf-8"))["arkan"]
    roman = {row["slug"]: row["roman"] for row in arkan}
    foot_of = {row["urdu"]: roman[row["cycle"][0]] for row in rows if len(row["cycle"]) == 1}
    for parts, starts in guide.RINGS:
        assert len(parts) == len(starts)
        for i, (bahr, rukn) in enumerate(starts):
            assert foot_of[bahr] == rukn
            turned = (*parts[i:], *parts[:i])
            assert [u for _, u in turned] == [u for _, u in guide.ARKAN[rukn]]


def test_every_zihaf_does_what_the_data_says() -> None:
    rows = yaml.safe_load((DATA / "arkan.yaml").read_text(encoding="utf-8"))["arkan"]
    slug = {row["roman"]: row["slug"] for row in rows}
    zihafat = yaml.safe_load((DATA / "zihafat.yaml").read_text(encoding="utf-8"))["zihafat"]
    effects = {row["slug"]: row["effects"] for row in zihafat}
    for name, before, after, _ in guide.ZIHAFAT:
        assert effects[name][slug[before]] == slug[after]


def test_syllables_weigh_what_the_engine_says(services: Services) -> None:
    for word, pieces, weights in guide.WORDS:
        assert len(pieces) == len(weights)
        best = services.engine.scan(word, services.config).candidates[0]
        assert best.word_weights == (weights,)
    for line in guide.SHER:
        best = services.engine.scan(line, services.config).dominant
        assert best is not None and best.meter.slug == "hazaj_musamman_salim"
        assert [w for word in best.word_weights for w in word] == [*guide.SHER_FOOT] * 4
    assert all(len(line) == 4 for foot in guide.SHER_SYLLABLES for line in foot)


@pytest.mark.parametrize(("kind", "words", "_why"), guide.FAULTY)
def test_the_engine_finds_each_fault_shown(
    services: Services, kind: QafiyaFaultKind, words: tuple[str, ...], _why: str
) -> None:
    found = find_qafiya(services.qafiya, guide.as_ghazal(words), Form.GHAZAL).groups[0].result
    assert {fault.kind for fault in found.faults} == {kind}


def test_every_fault_of_the_qafiya_is_shown() -> None:
    assert sorted(kind for kind, _, _ in guide.FAULTY) == sorted(QafiyaFaultKind)


def test_the_pause_falls_where_the_page_draws_it(services: Services) -> None:
    kept, lost = (
        services.engine.scan(" ".join(halves), services.config).dominant
        for halves in (guide.PAUSE_KEPT, guide.PAUSE_LOST)
    )
    assert kept is not None and lost is not None and kept.meter == lost.meter
    assert services.terms.split_word(kept) is None
    assert services.terms.split_word(lost) == len(guide.PAUSE_LOST[0].split()) - 1
    for halves, best in ((guide.PAUSE_KEPT, kept), (guide.PAUSE_LOST, lost)):
        weights = best.word_weights
        at = len(halves[0].split())
        first, second = (sum(map(len, half)) for half in (weights[:at], weights[at:]))
        assert first - second in (0, 1)  # a short may be added before the pause


def test_every_line_shown_fits_and_uses_the_license_named(services: Services) -> None:
    built = guide.build_guide(services)
    used = [{k.value for s in t.syllables for k in s.licenses} for t, _ in built.licensed]
    for (kind, _, _), seen in zip(guide.LICENSED, used, strict=True):
        assert kind.value in seen
    assert not any(t.differs for t, _ in built.licensed)
    assert built.broken.differs and not built.line.differs
    best = services.engine.scan(guide.METER_LINE, services.config).dominant
    assert best is not None and best.meter == built.meter
    assert built.meter.name_urdu.partition(" / ")[0].split() == [
        word for word, _ in guide.METER_NAME
    ]


def test_the_commonest_meters_are_counted_by_ghazal(services: Services) -> None:
    meters = services.registry.meters()
    lines = [
        GoldenLine("mir", str(n), i, "", (meters[n % 3 == 0],)) for n in range(4) for i in (1, 2)
    ]
    built = guide.build_guide(services, lines)
    assert built.ghazals == 4
    assert sum(count for _, count in built.used) == 4


def test_the_rows_of_a_taqti_are_explained_in_their_order(client: TestClient) -> None:
    html = client.get("/").text
    shown = re.search(r'(?s)<table class="taqti">(.*?)</table>', html)
    assert shown is not None
    assert re.findall(r'<th scope="row">(.*?)</th>', shown[1]) == [row for row, _ in guide.ROWS]
