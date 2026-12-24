"""Islah in the CLI, the API, the page and the MCP server."""

from __future__ import annotations

import json
import re

import pytest
from fastapi.testclient import TestClient
from fastmcp.exceptions import ToolError
from typer.testing import CliRunner

from aruuz.adapters.bootstrap import Services
from aruuz.adapters.cli import app
from aruuz.adapters.limits import MAX_ISLAH_LINES

from .conftest import AAH, KAUN
from .test_pages import visible
from .test_qafiya import call

EXTRA = AAH.replace("اک عمر", "اب اک عمر")
POEM = f"{AAH}\n{KAUN}\n{EXTRA}"
RAMAL = "ramal_musamman_makhbun_mahzuf"
HINDI = "الٹی ہو گئیں سب تدبیریں کچھ نہ دوا نے کام کیا"


def test_every_adapter_gives_the_same_answer(client: TestClient, services: Services) -> None:
    api = client.post("/api/islah", json={"text": POEM}).json()
    cli = CliRunner().invoke(app, ["islah", "--json", "-"], input=POEM)
    assert json.loads(cli.output) == api == call(services, "islah", text=POEM)
    assert api["meter"]["slug"] == RAMAL
    assert [line["fits"] for line in api["lines"]] == [True, True, False]
    offered = api["lines"][2]["suggestions"]
    assert {"kind": "drop", "before": "اب", "after": ""}.items() <= next(
        s for s in offered if s["text"] == AAH
    ).items()


def test_the_command_prints_breaks_and_suggestions() -> None:
    result = CliRunner().invoke(app, ["islah", "-", "--meter", RAMAL], input=EXTRA)
    assert result.exit_code == 0
    assert f"drop: {AAH}" in result.output


def test_an_unknown_meter_is_an_error_everywhere(client: TestClient, services: Services) -> None:
    body = {"text": AAH, "meter": "sonnet"}
    assert client.post("/api/islah", json=body).status_code == 404
    assert client.post("/islah", data={"text": AAH, "bahr": "sonnet"}).status_code == 404
    assert CliRunner().invoke(app, ["islah", "-", "--meter", "sonnet"], input=AAH).exit_code == 2
    with pytest.raises(ToolError, match="sonnet"):
        call(services, "islah", text=AAH, meter="sonnet")


def test_a_long_poem_is_refused(client: TestClient) -> None:
    text = "\n".join([AAH] * (MAX_ISLAH_LINES + 1))
    answer = client.post("/api/islah", json={"text": text})
    assert (answer.status_code, answer.json()["error"]["code"]) == (422, "too_many_for_islah")
    assert client.post("/islah", data={"text": text}).status_code == 422


def test_the_page_opens_with_an_example(client: TestClient) -> None:
    page = client.get("/islah")
    assert page.status_code == 200
    assert "نکال" in visible(page.text) or "جگہ" in visible(page.text)
    assert 'href="/islah" aria-current="page"' in page.text


def test_the_page_shows_what_to_change(client: TestClient) -> None:
    page = client.post("/islah", data={"text": POEM, "bahr": ""})
    text = visible(page.text)
    assert "«اب» نکال کر" in text
    assert not re.search("[A-Za-z]", text)
    fragment = client.post("/islah", data={"text": POEM}, headers={"HX-Request": "true"})
    assert "<html" not in fragment.text
    assert "«اب» نکال کر" in visible(fragment.text)


def test_the_chosen_meter_stays_chosen(client: TestClient) -> None:
    page = client.post("/islah", data={"text": EXTRA, "bahr": RAMAL}).text
    assert re.search(rf'value="{RAMAL}" selected', page)


def test_the_page_says_why_it_is_silent(client: TestClient) -> None:
    broken = client.post("/islah", data={"text": f"{HINDI}\n{HINDI}\n{HINDI} اب تو ہم نے"})
    assert "لچک" in visible(broken.text)
    alone = client.post("/islah", data={"text": "کون جیتا ہے"})
    assert "بحر چن" in visible(alone.text)
    assert client.post("/islah", data={"text": ""}).status_code == 422
