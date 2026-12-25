"""The JSON shape shared by the web API and the CLI."""

from __future__ import annotations

import json

from aruuz.adapters.bootstrap import Services
from aruuz.adapters.serialize import meter_to_dict, result_to_dict

from .conftest import AAH, AMBIGUOUS, INSERTED, NEAR_MISS, RAMAL_POEM, STRAY


def test_a_match_carries_everything_the_engine_knows(services: Services) -> None:
    data = result_to_dict(services.engine.scan(AAH, services.config), services.terms)
    json.dumps(data)  # plain JSON types only
    assert data["raw"] == AAH
    assert data["matched"] is True
    best = data["candidates"][0]
    assert best["meter"]["slug"] == "ramal_musamman_makhbun_mahzuf"
    assert best["meter"]["name_urdu"].startswith("رمل مثمن مخبون محذوف")
    assert [f["urdu"] for f in best["feet"]][:2] == ["فاعلاتن", "فَعِلاتن"]
    weights = [f["weights"] for f in best["feet"]]
    assert weights == [[2, 1, 2, 2], [1, 1, 2, 2], [1, 1, 2, 2], [2, 2]]
    assert best["meter"]["lineage"][0]["zihaf"] == "khabn"
    assert best["meter"]["lineage"][0]["urdu"] == "خبن"
    assert best["licenses"]
    for used in best["licenses"]:
        assert AAH[used["span"]["start"] : used["span"]["end"]]
    for word in data["words"]:
        assert AAH[word["span"]["start"] : word["span"]["end"]] == word["raw"]
    assert [w for word in best["word_weights"] for w in word] == [w for f in weights for w in f]


def test_a_near_miss_says_where_it_breaks(services: Services) -> None:
    data = result_to_dict(services.engine.scan(NEAR_MISS, services.config), services.terms)
    assert data["matched"] is False
    assert data["candidates"]
    first = data["candidates"][0]["divergences"][0]
    assert set(first) == {"kind", "position", "expected", "actual", "word_index", "note"}


def test_every_meter_has_urdu_names_throughout(services: Services) -> None:
    for meter in services.registry.meters():
        data = meter_to_dict(meter, services.terms)
        assert all(f["urdu"] for f in data["feet"])
        assert all(step["urdu"] for step in data["lineage"])


def test_an_ambiguous_line_carries_its_rivals(services: Services) -> None:
    data = result_to_dict(services.engine.scan(AMBIGUOUS, services.config), services.terms)
    assert data["ambiguous"] is True
    assert "ramal_musamman_makhbun_mahzuf" in {m["slug"] for m in data["rivals"]}
    sure = result_to_dict(services.engine.scan(NEAR_MISS, services.config), services.terms)
    assert sure["ambiguous"] is False
    assert sure["rivals"] == []


def test_breaks_and_departures_are_carried(services: Services) -> None:
    poem = [*RAMAL_POEM, INSERTED, STRAY]
    results = services.engine.scan_lines(poem, services.config)
    *_, broken, stray = (result_to_dict(r, services.terms) for r in results)
    json.dumps([broken, stray])
    assert len(broken["candidates"][0]["breaks"]) > 1
    assert set(broken["candidates"][0]["breaks"][0]) == {"first", "words"}
    assert broken["departure"] is None
    assert stray["matched"] is True
    assert stray["departure"]["meter"]["slug"] == "ramal_musamman_mahzuf"
    assert stray["departure"]["divergences"]
