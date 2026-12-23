"""The golden dataset: scored against its own answers, and shown on the site."""

from __future__ import annotations

import json
import re
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aruuz.adapters.bootstrap import Services
from aruuz.adapters.corpus import Corpus
from aruuz.adapters.golden import GoldenLine, Outcome, load_golden, score, summarise
from aruuz.adapters.web.app import create_app

from .conftest import AAH, KAUN, LOCAL, NAQSH, NEAR_MISS
from .test_pages import visible

RAMAL, MAKHBUN = "ramal_musamman_mahzuf", "ramal_musamman_makhbun_mahzuf"
PAGE = "/kalam/tajziya/pritchett"


def _row(key: str, raw: str, name: str, ident: int | None) -> dict[str, object]:
    return {"key": key, "raw": raw, "expected_meter": name, "expected_meter_id": ident}


ROWS = [
    _row("ghalib|001.01.1", NAQSH, "رمل مثمن محذوف", 25),
    _row("ghalib|001.01.2", NEAR_MISS, "ہزج مثمن سالم", 0),
    _row("mir|0002.01.1", AAH, "رمل مثمن محذوف", 25),  # a wrong answer key, on purpose
    _row("mir|0002.01.2", KAUN, "رمل مثمن سالم مخبون محذوف", None),
]


@pytest.fixture(scope="module")
def lines(services: Services, tmp_path_factory: pytest.TempPathFactory) -> tuple[GoldenLine, ...]:
    path = tmp_path_factory.mktemp("golden") / "pritchett.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in ROWS), encoding="utf-8")
    return load_golden(path, services)


def test_the_answer_is_read_by_id_or_by_name(lines: tuple[GoldenLine, ...]) -> None:
    assert [(x.poet, x.ghazal, x.number) for x in lines] == [
        ("ghalib", "001", 1),
        ("ghalib", "001", 2),
        ("mir", "0002", 1),
        ("mir", "0002", 2),
    ]
    assert lines[0].expected[0].slug == RAMAL
    assert MAKHBUN in {m.slug for m in lines[3].expected}


def test_a_missing_file_is_no_lines(services: Services, tmp_path: Path) -> None:
    assert load_golden(tmp_path / "none.jsonl", services) == ()


def test_each_line_is_right_wrong_or_without_a_bahr(
    services: Services, lines: tuple[GoldenLine, ...]
) -> None:
    records = [r for ghazal in score(services, lines) for r in ghazal]
    assert [r.outcome for r in records] == [
        Outcome.RIGHT,
        Outcome.NONE,
        Outcome.WRONG,
        Outcome.RIGHT,
    ]
    found = summarise(records)
    assert (found.lines, found.ghazals, found.right) == (4, 2, 2)
    assert (found.outcomes[Outcome.WRONG], found.outcomes[Outcome.NONE]) == (1, 1)
    assert found.meters[0].lines == 2  # two lines expect Ramal; one was found
    assert (found.meters[0].meter.slug, found.meters[0].right) == (RAMAL, 1)
    ((expected, got, count),) = found.confusions
    assert (expected.slug, got.slug, count) == (RAMAL, MAKHBUN, 1)
    assert found.broken_words


@pytest.fixture(scope="module")
def site(
    services: Services, corpus: Corpus, lines: tuple[GoldenLine, ...]
) -> Iterator[TestClient]:
    app = create_app(services, corpus, golden=lines)
    with TestClient(app, base_url=LOCAL, raise_server_exceptions=False) as client:
        for _ in range(100):
            if "data-ready" in client.get(PAGE).text:
                break
            time.sleep(0.05)
        yield client


def test_the_analysis_page_leads_to_the_golden_set(site: TestClient) -> None:
    html = site.get("/kalam/tajziya").text
    assert f'href="{PAGE}"' in html


@pytest.mark.parametrize(
    "path",
    [PAGE, f"{PAGE}?shair=mir", f"{PAGE}/misre?qism=ghalat", f"{PAGE}/mir/0002"],
)
def test_golden_pages_are_in_urdu_only(site: TestClient, path: str) -> None:
    response = site.get(path)
    assert response.status_code == 200
    assert re.findall(r"[A-Za-z]+", visible(response.text)) == []


def test_lists_can_be_narrowed(site: TestClient) -> None:
    wrong = site.get(f"{PAGE}/misre?qism=ghalat").text
    assert "آہ کو" in wrong and "نقش" not in wrong
    assert "آہ کو" in site.get(f"{PAGE}/misre?bahr={RAMAL}&mili={MAKHBUN}").text
    assert "آہ کو" not in site.get(f"{PAGE}/misre?shair=ghalib").text
    assert "آہ کو" not in site.get(f"{PAGE}?shair=ghalib").text


def test_a_ghazal_shows_the_bahr_it_should_have(site: TestClient) -> None:
    html = site.get(f"{PAGE}/ghalib/001").text
    assert "نقش" in html and "ہزج مثمن سالم" in html


@pytest.mark.parametrize("path", ["/x/1", "/ghalib/999", "?shair=x", "/misre?safha=9"])
def test_unknown_parts_are_not_found(site: TestClient, path: str) -> None:
    assert site.get(PAGE + path).status_code == 404


def test_without_the_dataset_there_is_no_page(client: TestClient) -> None:
    assert client.get(PAGE).status_code == 404
    assert PAGE not in client.get("/kalam/tajziya").text
