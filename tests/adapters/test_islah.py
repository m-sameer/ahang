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

from .conftest import AAH, KAUN, NEAR_MISS
from .test_pages import visible
from .test_qafiya import call

EXTRA = AAH.replace("اک عمر", "اب اک عمر")
POEM = f"{AAH}\n{KAUN}\n{EXTRA}"
NOTHING = "\u00d7"  # the sign for a syllable the meter has no place for
RAMAL = "ramal_musamman_makhbun_mahzuf"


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


def rows(html: str) -> dict[str, list[str]]:
    """The weights of the first line drawn, by row; blank where there is none."""
    found: dict[str, list[str]] = {}
    for name in ("taqti", "wazn"):
        row = re.search(rf'<tr class="weights {name}">(.*?)</tr>', html, re.S)
        assert row is not None
        cells = re.findall(r'<td[^>]*><span aria-hidden="true">(.*?)</span>', row[1])
        found[name] = cells
    return found


def check(client: TestClient, misra: str) -> str:
    answer = client.post("/islah/misra", data={"misra": misra, "bahr": RAMAL, "number": "3"})
    assert answer.status_code == 200
    return answer.text


def test_the_page_opens_with_an_example(client: TestClient) -> None:
    page = client.get("/islah")
    assert page.status_code == 200
    assert "وزن سے باہر" in visible(page.text)
    assert 'href="/islah" aria-current="page"' in page.text


def test_the_page_compares_weights_and_suggests_nothing(client: TestClient) -> None:
    page = client.post("/islah", data={"text": POEM, "bahr": ""})
    text = visible(page.text)
    assert "<mark>" in page.text
    assert not any(word in text for word in ("تجویز", "نکال", "کی جگہ"))
    assert not re.search("[A-Za-z]", text)
    fragment = client.post("/islah", data={"text": POEM}, headers={"HX-Request": "true"})
    assert "<html" not in fragment.text
    assert "<mark>" in fragment.text


def test_every_line_can_be_folded_and_edited(client: TestClient) -> None:
    page = client.post("/islah", data={"text": POEM}).text
    assert len(re.findall(r"<details", page)) == 3
    assert len(re.findall(r"<details open", page)) == 1  # the broken one
    assert re.findall(r'name="misra"[^>]*value="([^"]*)"', page) == POEM.split("\n")


def test_a_syllable_too_many_stands_against_nothing(client: TestClient) -> None:
    html = check(client, EXTRA)
    found = rows(html)
    assert len(found["taqti"]) == len(found["wazn"]) == 15
    assert found["wazn"].count(NOTHING) == 1
    assert "؟" not in found["taqti"]
    assert "وزن سے باہر" in visible(html)


def test_a_syllable_too_few_is_a_question_mark(client: TestClient) -> None:
    found = rows(check(client, "کون جیتا ہے تری زلف کے سر"))
    assert found["taqti"][-3:] == ["؟"] * 3
    assert found["taqti"].count("؟") == 3
    assert len(found["wazn"]) == 14
    assert NOTHING not in found["wazn"]


def test_a_mended_line_is_in_the_meter(client: TestClient) -> None:
    html = check(client, AAH)
    found = rows(html)
    assert found["taqti"] == found["wazn"]
    assert "<mark>" not in html
    assert 'id="misra-3-hal" hx-swap-oob="true"' in html
    assert "وزن میں ہے" in visible(html)


def test_an_unwritten_izafat_is_pointed_at(client: TestClient) -> None:
    body = {"misra": "کاغذی ہے پیرہن ہر پیکر تصویر کا", "bahr": "ramal_musamman_mahzuf"}
    text = visible(client.post("/islah/misra", data=body).text)
    assert "«پیکر» پر اضافت" in text


def test_a_line_being_typed_never_breaks_the_page(client: TestClient) -> None:
    for misra in ("", "ک", "abc", "؟"):
        assert "<html" not in check(client, misra)
    body = {"misra": AAH, "bahr": "sonnet"}
    assert client.post("/islah/misra", data=body).status_code == 404


def test_a_word_across_the_pause_is_explained(client: TestClient) -> None:
    """Every syllable is there, so no column is red."""
    body = {"misra": "پس ہم نہ نہ برا مانیں تو کون برا مانے", "bahr": "hazaj_musamman_akhrab_salim"}
    html = client.post("/islah/misra", data=body).text
    assert "وزن سے باہر" in visible(html)
    assert "درمیانی وقفے" in visible(html)


def test_the_chosen_meter_stays_chosen(client: TestClient) -> None:
    page = client.post("/islah", data={"text": EXTRA, "bahr": RAMAL}).text
    assert re.search(rf'value="{RAMAL}" selected', page)


def test_a_draft_with_no_line_in_meter_gets_the_nearest(client: TestClient) -> None:
    page = client.post("/islah", data={"text": NEAR_MISS})
    assert "قریب ترین" in visible(page.text)
    assert client.post("/islah", data={"text": ""}).status_code == 422
