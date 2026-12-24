"""Web pages: Urdu only, right to left, and true to the poet's text."""

from __future__ import annotations

import re
from html import unescape

import pytest
from fastapi.testclient import TestClient

from aruuz.adapters.bootstrap import Services
from aruuz.adapters.corpus import Corpus
from aruuz.adapters.web.app import create_app

from .conftest import AAH, KAUN, LOCAL, NEAR_MISS, RESTORED

SLUG = "ramal_musamman_makhbun_mahzuf"
PAGES = [
    "/",
    "/qafiya",
    "/islah",
    "/buhur",
    f"/buhur/{SLUG}",
    "/kalam",
    "/kalam/ghalib",
    "/kalam/ghalib/p-1",
    "/kalam/ghalib/masail",
    "/kalam/tajziya",
    "/kalam/tajziya?kitab=ghalib",
    "/no-such-page",
]


def visible(html: str) -> str:
    """The text a reader sees or hears, without markup."""
    html = re.sub(r"(?s)<(script|style|code)\b.*?</\1>", " ", html)
    spoken = " ".join(re.findall(r'(?:aria-label|title|placeholder|alt)="([^"]*)"', html))
    return unescape(re.sub(r"(?s)<[^>]+>", " ", html) + " " + spoken)


@pytest.mark.parametrize("path", PAGES)
def test_pages_are_in_urdu_only(client: TestClient, path: str) -> None:
    html = client.get(path).text
    assert '<html lang="ur" dir="rtl">' in html
    assert re.findall(r"[A-Za-z]+", visible(html)) == []


@pytest.mark.parametrize("path", PAGES)
def test_pages_load_nothing_from_elsewhere(client: TestClient, path: str) -> None:
    response = client.get(path)
    assert not re.findall(r'(?:src|href|action)="(?:https?:)?//', response.text)
    assert "default-src 'self'" in response.headers["content-security-policy"]


def test_static_files_are_served(client: TestClient) -> None:
    html = client.get("/").text
    for url in re.findall(r'(?:src|href)="(/static/[^"]+)"', html):
        assert client.get(url).status_code == 200, url


def test_scan_shows_the_line_its_feet_and_its_meter(client: TestClient) -> None:
    html = client.post("/", data={"text": AAH}).text
    assert "رمل مثمن مخبون محذوف" in html
    assert AAH in visible(html).replace("\n", "")
    assert "<html" in html


def test_htmx_gets_only_the_result(client: TestClient) -> None:
    html = client.post("/", data={"text": AAH}, headers={"HX-Request": "true"}).text
    assert "<html" not in html
    assert "رمل" in html


def test_the_cells_of_a_taqti_line_up(client: TestClient) -> None:
    html = client.post("/", data={"text": f"{AAH}\n{KAUN}"}).text
    tables = re.findall(r'(?s)<table class="taqti.*?</table>', html)
    assert len(tables) == 2
    for table in tables:
        rows = re.findall(r"(?s)<tr.*?</tr>", table)
        widths = {
            sum(int(n or 1) for n in re.findall(r'<t[dh](?:[^>]*?colspan="(\d+)")?', row))
            for row in rows
        }
        assert len(widths) == 1


def test_a_near_miss_marks_the_word_and_names_the_nearest(client: TestClient) -> None:
    html = client.post("/", data={"text": NEAR_MISS}).text
    assert "<mark" in html
    assert "ہزج" in html
    # The raw line survives the highlighting untouched.
    line = re.search(r'(?s)<p class="misra[^>]*>(.*?)</p>', html)
    assert line and re.sub(r"<[^>]+>", "", line[1]).strip() == NEAR_MISS


def test_pasted_html_is_escaped(client: TestClient) -> None:
    text = f'<script>alert(1)</script> {AAH} "><img src=x onerror=alert(1)>'
    html = client.post("/", data={"text": text}).text
    assert "<script>alert" not in html
    assert "<img" not in html


def test_empty_or_oversized_input_explains_itself(client: TestClient) -> None:
    for text in ("", "   ", "ا" * 5000):
        response = client.post("/", data={"text": text})
        assert response.status_code == 422
        assert 'role="alert"' in response.text


def test_meter_page_shows_the_derivation(client: TestClient) -> None:
    text = visible(client.get(f"/buhur/{SLUG}").text)
    assert "خبن" in text
    assert "حذف" in text


def test_corpus_pages(client: TestClient) -> None:
    book = client.get("/kalam/ghalib").text
    assert "آہ کو چاہیے" in book
    assert "خمسہ" in book  # lines outside a poem are listed under their source
    poem = client.get("/kalam/ghalib/p-1").text
    assert "رمل مثمن مخبون محذوف" in poem
    for path in ("/kalam/iqbal", "/kalam/nobody", "/kalam/ghalib/nothing"):
        assert client.get(path).status_code == 404


def test_problem_lines_can_be_filtered(client: TestClient) -> None:
    unmatched = client.get("/kalam/ghalib/masail?qism=bebahr").text
    assert "ہزاروں" in unmatched
    assert "نقش" not in unmatched
    other = client.get("/kalam/ghalib/masail?qism=mukhtalif").text
    assert "نقش" in other
    assert "ہزاروں" not in other
    assert client.get("/kalam/ghalib/masail?qism=x").status_code == 422


def test_without_a_corpus_the_page_says_how_to_get_it(services: Services) -> None:
    with TestClient(create_app(services, Corpus(books=())), base_url=LOCAL) as client:
        response = client.get("/kalam")
        assert response.status_code == 200
        assert "scripts/fetch_corpus.py" in response.text


def test_a_corrupt_line_is_shown_with_the_line_restored(client: TestClient) -> None:
    html = client.get("/kalam/ghalib/p-1").text
    assert f"درست مصرع: {RESTORED}" in html
    assert html.count("درست مصرع") == 1
