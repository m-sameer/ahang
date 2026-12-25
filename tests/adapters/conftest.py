"""One set of services, and a tiny corpus in the format of m-sameer/nusakh."""

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aruuz.adapters.bootstrap import Services, build_services
from aruuz.adapters.corpus import Corpus, load_corpus
from aruuz.adapters.web.app import create_app

DATA = Path(__file__).resolve().parents[2] / "data"

LOCAL = "http://127.0.0.1"
AAH = "آہ کو چاہیے اک عمر اثر ہونے تک"
KAUN = "کون جیتا ہے تری زلف کے سر ہونے تک"
AMBIGUOUS = "وحشتِ خوابِ عدم شورِ تماشا ہے اسد"  # ramal, mahzuf or makhbun mahzuf
RAMAL_POEM = [
    "نقش فریادی ہے کس کی شوخیِ تحریر کا",
    "کاغذی ہے پیرہن ہر پیکرِ تصویر کا",
    "جذبۂ بے اختیارِ شوق دیکھا چاہیے",
]
INSERTED = "سینۂ شمشیر سے بہت باہر ہے دم شمشیر کا"  # بہت is put in
STRAY = "ہزاروں خواہشیں ایسی کہ ہر خواہش پہ دم نکلے"  # in hazaj
NAQSH = "نقش فریادی ہے کس کی شوخیٔ تحریر کا"
NEAR_MISS = "ہزاروں خواہشیں ایسی کہ ہر خواہش پہ دم"
RESTORED = "ہزاروں خواہشیں ایسی کہ ہر خواہش پہ دم نکلے"


def _row(poem: str | None, title: str | None, text: str, source: str) -> dict[str, object]:
    return {
        "poem_id": poem,
        "poem_title": title,
        "section": "diwan",
        "section_head": "دیوانِ غالبؔ",
        "diwan_head": None,
        "genre": "diwan-ghazaliyat",
        "couplet_n": "1",
        "text": text,
        "source": source,
    }


@pytest.fixture(scope="session")
def services() -> Services:
    return build_services(DATA)


@pytest.fixture(scope="session")
def corpus(tmp_path_factory: pytest.TempPathFactory) -> Corpus:
    folder = tmp_path_factory.mktemp("corpus")
    rows = [
        _row("p-1", "آہ کو چاہیے", AAH, "a/b.html.pm"),
        _row("p-1", "آہ کو چاہیے", KAUN, "a/b.html.pm"),
        _row("p-1", "آہ کو چاہیے", NAQSH, "a/b.html.pm"),
        _row("p-1", "آہ کو چاہیے", NEAR_MISS, "a/b.html.pm"),
        _row("p-2", None, NAQSH, "a/c.html.pm"),
        _row(None, None, KAUN, "a/%D8%AE%D9%85%D8%B3%DB%81.html.pm"),
    ]
    text = "\n".join(json.dumps(r, ensure_ascii=False) for r in rows)
    (folder / "kulliyat-e-ghalib.jsonl").write_text(text, encoding="utf-8")
    notes = folder / "corruptions.yaml"
    notes.write_text(
        "corruptions:\n"
        f"  - {{book: ghalib, poem: p-1, text: {NEAR_MISS}, restored: {RESTORED}, note: cut}}\n",
        encoding="utf-8",
    )
    return load_corpus(folder, notes)


@pytest.fixture(scope="session")
def client(services: Services, corpus: Corpus) -> Iterator[TestClient]:
    app = create_app(services, corpus)
    with TestClient(app, base_url=LOCAL, raise_server_exceptions=False) as client:
        for _ in range(100):
            if "data-ready" in client.get("/kalam/ghalib").text:
                break
            time.sleep(0.05)
        yield client
