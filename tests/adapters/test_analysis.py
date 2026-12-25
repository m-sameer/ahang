"""Comparing the engines: every measure worked out by hand on tiny inputs."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aruuz.adapters.analysis import Agreement, LineRecord, analyse
from aruuz.adapters.bootstrap import Services
from aruuz.adapters.corpus import Corpus, Poem, load_corpus
from aruuz.adapters.legacy import load_legacy
from aruuz.adapters.web.app import create_app

from .conftest import AAH, DATA, KAUN, LOCAL, NAQSH, NEAR_MISS

RAMAL = "رمل مثمن محذوف"
MAKHBUN = "رمل مثمن مخبون محذوف"
A, B = "ramal_musamman_mahzuf", "ramal_musamman_makhbun_mahzuf"
POEM = Poem("p", "عنوان", "دیوان", ("x",) * 4)


def record(
    services: Services, number: int, now: str | None, old: str | None, poem: Poem = POEM
) -> LineRecord:
    def meters(slug: str | None):  # type: ignore[no-untyped-def]
        return (services.registry.by_slug(slug),) if slug else ()

    return LineRecord(
        book="ghalib",
        poem=poem,
        number=number,
        text=f"مصرع {number}",
        current=services.registry.by_slug(now) if now else None,
        current_fits=1 if now else 0,
        in_poem=services.registry.by_slug(now) if now else None,
        legacy=meters(old),
        legacy_name="نام" if old else None,
        legacy_fits=2 if old else 0,
        licenses=(),
        broken=() if now else ("دم",),
        ms=1.0,
        legacy_ms=100.0,
    )


def test_each_line_falls_into_one_kind_of_agreement(services: Services) -> None:
    lines = [
        record(services, 1, A, A),
        record(services, 2, A, B),
        record(services, 3, A, None),
        record(services, 4, None, B),
        record(services, 5, None, None),
    ]
    assert [r.agreement for r in lines] == [
        Agreement.SAME,
        Agreement.DIFFERENT,
        Agreement.ONLY_CURRENT,
        Agreement.ONLY_LEGACY,
        Agreement.NEITHER,
    ]
    found = analyse(lines)
    assert (found.current.found, found.legacy.found, found.lines) == (3, 3, 5)
    assert sum(found.agreement.values()) == 5


def test_any_two_rubai_patterns_agree(services: Services) -> None:
    rubai = [m.slug for m in services.registry.meters() if m.category == "rubai"]
    assert record(services, 1, rubai[0], rubai[5]).agreement is Agreement.SAME


def test_consistency_counts_lines_in_the_bahr_most_of_the_poem_has(services: Services) -> None:
    lines = [
        record(services, 1, A, B),
        record(services, 2, A, A),
        record(services, 3, A, None),
        record(services, 4, None, A),
    ]
    found = analyse(lines)
    assert found.current.consistent == 3
    assert found.legacy.consistent == 2


def test_the_poem_settles_a_disagreement_only_where_both_see_the_same_bahr(
    services: Services,
) -> None:
    agreed = [record(services, n, A, A) for n in (1, 2)]
    lines = [*agreed, record(services, 3, A, B), record(services, 4, B, A)]
    other = replace(POEM, id="q")
    # In this poem the engines see different bahrs, so it settles nothing.
    lines += [record(services, n, A, B, other) for n in (1, 2)]
    verdict = analyse(lines).verdict
    assert (verdict.current, verdict.legacy, verdict.neither) == (1, 1, 0)


def test_counts_of_words_and_ambiguity(services: Services) -> None:
    found = analyse([record(services, 1, A, B), record(services, 2, None, None)])
    assert found.broken_words[0] == ("دم", 1)
    assert found.current.single == 1
    assert found.legacy.single == 0
    assert found.current.median_ms == 1.0


def test_an_empty_selection_has_no_shares() -> None:
    assert analyse([]).lines == 0


# --- with the baseline ----------------------------------------------------------


def _baseline(path: Path, lines: list[tuple[str, str | None]]) -> Path:
    rows = [
        {
            "raw": raw,
            "source": {"corpus_id": "kulliyat-e-ghalib"},
            "candidates": [
                {"meter_name": name or "No meter match found", "meter_id": 1 if name else None}
            ],
            "dominant": name or "No meter match found",
            "ms": 100.0,
        }
        for raw, name in lines
    ]
    path.write_text("\n".join(json.dumps(r) for r in rows), encoding="utf-8")
    return path


ALL = [(AAH, MAKHBUN), (KAUN, RAMAL), (NAQSH, RAMAL), (NEAR_MISS, None), (NAQSH, None),
       (KAUN, MAKHBUN)]  # fmt: skip


def test_a_baseline_of_other_text_is_refused(corpus: Corpus, tmp_path: Path) -> None:
    path = _baseline(tmp_path / "b.jsonl", [(KAUN, RAMAL), *ALL[1:]])
    assert load_legacy(path, corpus) == {}
    assert load_legacy(tmp_path / "missing.jsonl", corpus) == {}


@pytest.fixture(scope="module")
def compared(
    services: Services, corpus: Corpus, tmp_path_factory: pytest.TempPathFactory
):  # type: ignore[no-untyped-def]
    path = _baseline(tmp_path_factory.mktemp("b") / "baseline.jsonl", ALL)
    app = create_app(services, corpus, load_legacy(path, corpus))
    with TestClient(app, base_url=LOCAL, raise_server_exceptions=False) as client:
        for _ in range(100):
            if "data-ready" in client.get("/kalam/tajziya").text:
                break
        yield client


def test_the_comparison_page_and_its_lists(compared: TestClient) -> None:
    page = compared.get("/kalam/tajziya")
    assert page.status_code == 200
    assert "پرانا انجن" in page.text
    lines = compared.get("/kalam/tajziya/misre?farq=mukhtalif").text
    assert "کون جیتا" in lines
    assert "ہزاروں" not in lines
    only = compared.get("/kalam/tajziya/misre?farq=sirf-naya").text
    assert "نقش" in only
    assert compared.get("/kalam/tajziya?kitab=nobody").status_code == 404
    assert compared.get("/kalam/tajziya/misre?farq=x").status_code == 422


def test_a_poem_shows_where_legacy_differed(compared: TestClient) -> None:
    html = compared.get("/kalam/ghalib/p-1").text
    assert "پرانے انجن" in html


def test_without_a_baseline_the_page_still_has_statistics(client: TestClient) -> None:
    html = client.get("/kalam/tajziya").text
    assert "پرانے انجن کا ریکارڈ" in html  # says that it is missing
    assert client.get("/kalam/tajziya/misre?farq=mukhtalif").status_code == 404


@pytest.mark.skipif(not (DATA / "corpus").is_dir(), reason="run scripts/fetch_corpus.py first")
def test_the_real_baseline_covers_the_real_corpus() -> None:
    corpus = load_corpus(DATA / "corpus")
    legacy = load_legacy(DATA.parent / "tests" / "golden" / "baseline.jsonl", corpus)
    assert {slug: len(lines) for slug, lines in legacy.items()} == {"ghalib": 8745, "iqbal": 9473}
    found = sum(line.name is not None for lines in legacy.values() for line in lines)
    assert found == 18218 - 3334


def test_the_verified_lines_score_both_engines(services: Services) -> None:
    from aruuz.adapters.legacy import Verified, check_verified

    golden = DATA.parent / "tests" / "golden"
    assert check_verified(golden, services) == Verified(22, 22, 21)
    assert check_verified(DATA, services) is None
