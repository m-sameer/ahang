"""JSON API: same answers as the engine, clear errors, safe in parallel."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import Any

from fastapi.testclient import TestClient

from aruuz.adapters.bootstrap import Services
from aruuz.adapters.limits import MAX_LINE_CHARS, MAX_LINES

from .conftest import AAH, KAUN, NAQSH


def test_golden_lines_get_the_same_answer_everywhere(
    client: TestClient, services: Services, golden: list[dict[str, Any]]
) -> None:
    for entry in golden:
        engine = services.engine.scan(entry["raw"], services.config)
        body = client.post("/api/scan", json={"line": entry["raw"]}).json()
        slugs = [c["meter"]["slug"] for c in body["candidates"]]
        assert slugs == [c.meter.slug for c in engine.candidates], entry["raw"]


def test_a_poem_has_a_meter_and_flags_the_line_that_leaves_it(client: TestClient) -> None:
    body = client.post("/api/poem", json={"text": f"{NAQSH}\n\n{AAH}\n{KAUN}"}).json()
    assert body["meter"]["slug"] == "ramal_musamman_makhbun_mahzuf"
    assert [line["follows_poem"] for line in body["lines"]] == [False, True, True]


def test_meters(client: TestClient, services: Services) -> None:
    meters = client.get("/api/meters").json()["meters"]
    assert len(meters) == len(services.registry.meters())
    one = client.get(f"/api/meters/{meters[0]['slug']}").json()
    assert one == meters[0]


def test_bad_input_is_a_clear_4xx(client: TestClient) -> None:
    for path, body in (
        ("/api/scan", {}),
        ("/api/scan", {"line": "   "}),
        ("/api/scan", {"line": "،۔!"}),
        ("/api/scan", {"line": "ا" * (MAX_LINE_CHARS + 1)}),
        ("/api/scan", {"line": f"{AAH}\n{KAUN}"}),
        ("/api/poem", {"text": "\n\n"}),
        ("/api/poem", {"text": "\n".join([AAH] * (MAX_LINES + 1))}),
    ):
        response = client.post(path, json=body)
        assert response.status_code == 422, body
        assert set(response.json()["error"]) == {"code", "message"}
    missing = client.get("/api/meters/no_such_meter")
    assert missing.status_code == 404
    assert missing.json()["error"]["code"] == "not_found"


def test_an_engine_failure_never_shows_a_traceback(
    client: TestClient, monkeypatch: Any, services: Services
) -> None:
    def fail(*_: object) -> None:
        raise RuntimeError("secret detail")

    monkeypatch.setattr(type(services.engine), "scan", fail)
    response = client.post("/api/scan", json={"line": AAH})
    assert response.status_code == 500
    assert "secret" not in response.text
    assert response.json()["error"]["code"] == "internal"


def test_parallel_requests_agree(client: TestClient) -> None:
    lines = [AAH, KAUN, NAQSH] * 20

    def slug(line: str) -> str:
        body = client.post("/api/scan", json={"line": line}).json()
        return body["candidates"][0]["meter"]["slug"]

    expected = {line: slug(line) for line in set(lines)}
    with ThreadPoolExecutor(8) as pool:
        assert list(pool.map(slug, lines)) == [expected[line] for line in lines]


def test_only_local_hosts_are_served(client: TestClient) -> None:
    assert client.get("/api/meters", headers={"host": "evil.example"}).status_code == 400
