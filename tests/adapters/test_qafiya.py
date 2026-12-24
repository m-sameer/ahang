"""The qafiya in the CLI, the API, the pages and the MCP server."""

from __future__ import annotations

import asyncio
import json
import re
from typing import Any

import pytest
from fastapi.testclient import TestClient
from fastmcp import Client
from fastmcp.exceptions import ToolError
from typer.testing import CliRunner

from aruuz.adapters.bootstrap import Services
from aruuz.adapters.cli import app
from aruuz.adapters.corpus import Corpus
from aruuz.adapters.mcp import create_mcp
from aruuz.adapters.qafiya_golden import QafiyaCase, load_qafiya_cases, score_qafiya
from aruuz.adapters.web.app import create_app

from .conftest import AAH, DATA, KAUN, LOCAL
from .test_pages import visible

GHAZAL = (
    "نقش فریادی ہے کس کی شوخیٔ تحریر کا\nکاغذی ہے پیرہن ہر پیکرِ تصویر کا\n"
    "کاو کاوِ سخت جانیہائے تنہائی نہ پوچھ\nصبح کرنا شام کا لانا ہے جوئے شیر کا"
)
FAULTY = "یہ نار ہے\nوہ نور ہے"


def call(services: Services, tool: str, **arguments: Any) -> Any:
    async def run() -> Any:
        async with Client(create_mcp(services)) as client:
            return (await client.call_tool(tool, arguments)).data

    return asyncio.run(run())


def test_every_adapter_gives_the_same_answer(client: TestClient, services: Services) -> None:
    api = client.post("/api/qafiya", json={"text": GHAZAL}).json()
    cli = CliRunner().invoke(app, ["qafiya", "--json", "-"], input=GHAZAL)
    assert json.loads(cli.output) == api == call(services, "qafiya_check", text=GHAZAL)
    (group,) = api["groups"]
    assert group["lines"] == [0, 1, 3]
    assert group["result"]["qafiyas"] == ["تحریر", "تصویر", "شیر"]
    assert group["result"]["anatomy"]["radif"] == "کا"


def test_the_command_prints_rawi_and_faults() -> None:
    result = CliRunner().invoke(app, ["qafiya", "-"], input=FAULTY)
    assert result.exit_code == 0
    assert "rawi ر" in result.output
    assert "sinad" in result.output


def test_bad_input_is_explained(client: TestClient) -> None:
    assert client.post("/api/qafiya", json={"text": " "}).status_code == 422
    assert client.post("/api/qafiya", json={"text": "x", "form": "sonnet"}).status_code == 422
    assert CliRunner().invoke(app, ["qafiya", "-"], input="").exit_code == 2


def test_the_page_names_the_letters_and_the_fault(client: TestClient) -> None:
    page = client.post("/qafiya", data={"text": FAULTY, "sinf": "ghazal"}).text
    for word in ("ردیف", "حرفِ روی", "سناد", "نار / نور"):
        assert word in page


def test_a_permitted_difference_is_shown_as_a_remark(client: TestClient) -> None:
    text = "وہ پر ہے\nیہ کافر ہے"
    page = client.post("/qafiya", data={"text": text, "sinf": "ghazal"}).text
    assert "سنادِ توجیہ" in page
    assert "پر / کافر" in page
    assert "کوئی عیب نہیں ملا" in page
    assert re.findall(r"[A-Za-z]+", visible(page)) == []
    assert "sinad-e-tawjih" in CliRunner().invoke(app, ["qafiya", "-"], input=text).output


def test_the_chosen_form_decides_which_lines_rhyme(client: TestClient) -> None:
    text = "یہ نار ہے\nوہ کار ہے\nکیا بات\nوہ رات"
    page = client.post("/qafiya", data={"text": text, "sinf": "masnavi"}).text
    assert "۳ تا ۴" in page
    assert 'name="form"' not in page  # it would break htmx


def test_the_page_escapes_and_explains(client: TestClient) -> None:
    page = client.post("/qafiya", data={"text": "<b>نار</b>\n<b>کار</b>"}).text
    assert "<b>نار" not in page
    empty = client.post("/qafiya", data={"text": ""}, headers={"HX-Request": "true"})
    assert empty.status_code == 422
    assert "<html" not in empty.text


def test_a_poem_page_shows_its_qafiya(client: TestClient) -> None:
    page = client.get("/kalam/ghalib/p-1").text
    assert "حرفِ روی" in page


def test_mcp_scans_and_lists_meters(services: Services) -> None:
    slug = "ramal_musamman_makhbun_mahzuf"
    assert call(services, "scan_line", line=AAH)["candidates"][0]["meter"]["slug"] == slug
    assert call(services, "scan_poem", text=f"{AAH}\n{KAUN}")["meter"]["slug"] == slug
    assert slug in {m["slug"] for m in call(services, "meters_list")}
    assert call(services, "meter", slug=slug)["lineage"]


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [("scan_line", {"line": ""}), ("meter", {"slug": "nope"}), ("qafiya_check", {"text": ""})],
)
def test_mcp_mistakes_get_a_message(
    services: Services, tool: str, arguments: dict[str, str]
) -> None:
    with pytest.raises(ToolError):
        call(services, tool, **arguments)


def test_the_engine_against_the_transliteration(services: Services) -> None:
    folder = DATA.parent / "tests" / "golden"
    cases = load_qafiya_cases(folder / "qafiya.jsonl", folder / "qafiya_baseline.jsonl")
    found = score_qafiya(services.qafiya_of_lines, cases)
    assert found.radif == found.ghazals == 510
    assert found.qafiyas == found.lines
    assert found.vowels_right / found.vowels > 0.98
    assert found.accepted == found.both_accepted == 510 > found.legacy_accepted
    assert found.faults == []


def test_the_comparison_page_shows_both_engines(services: Services, corpus: Corpus) -> None:
    case = QafiyaCase(
        "mir", "0001", ("یہ نار ہے", "وہ نور ہے"), "ہے", ("نار", "نور"), ("", ""), True
    )
    found = score_qafiya(services.qafiya_of_lines, [case])
    with TestClient(create_app(services, corpus, rhymes=found), base_url=LOCAL) as client:
        html = client.get("/kalam/tajziya/qafiya").text
        assert "سناد: نار / نور" in html
        assert re.findall(r"[A-Za-z]+", visible(html)) == []


def test_mcp_offers_exactly_these_tools(services: Services) -> None:
    async def names() -> set[str]:
        async with Client(create_mcp(services)) as client:
            return {tool.name for tool in await client.list_tools()}

    expected = {"scan_line", "scan_poem", "qafiya_check", "islah", "meters_list", "meter"}
    assert asyncio.run(names()) == expected
