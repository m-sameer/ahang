"""The MCP server over HTTP, as a public server runs it."""

from __future__ import annotations

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from aruuz.adapters.bootstrap import Services
from aruuz.adapters.mcp import create_mcp, create_mcp_app

from .conftest import AAH, LOCAL

HOST = "ahang.example.org"
HEADERS = {"accept": "application/json, text/event-stream"}
CALL = {
    "jsonrpc": "2.0",
    "id": 1,
    "method": "tools/call",
    "params": {"name": "scan_line", "arguments": {"line": AAH}},
}


@pytest.fixture(scope="module")
def client(services: Services) -> Iterator[TestClient]:
    app = create_mcp_app(create_mcp(services), HOST)
    with TestClient(app, base_url=f"https://{HOST}") as client:
        yield client


def test_a_tool_answers_without_a_session(client: TestClient) -> None:
    response = client.post("/mcp", json=CALL, headers=HEADERS)
    assert response.status_code == 200
    assert "mcp-session-id" not in response.headers
    result = response.json()["result"]["structuredContent"]
    assert result["candidates"][0]["meter"]["slug"] == "ramal_musamman_makhbun_mahzuf"


def test_only_the_named_hosts_are_admitted(services: Services, client: TestClient) -> None:
    evil = {**HEADERS, "host": "evil.org"}
    assert client.post("/mcp", json=CALL, headers=evil).status_code == 421
    public = {**HEADERS, "host": HOST}
    with TestClient(create_mcp_app(create_mcp(services)), base_url=LOCAL) as local:
        assert local.post("/mcp", json=CALL, headers=HEADERS).status_code == 200
        assert local.post("/mcp", json=CALL, headers=public).status_code == 421


def test_pages_of_other_sites_are_refused(client: TestClient) -> None:
    headers = {**HEADERS, "origin": "https://evil.org"}
    assert client.post("/mcp", json=CALL, headers=headers).status_code == 403
