"""The offline script that proposes readings from Wiktionary."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

import propose_words
import pytest

from aruuz.scansion.compose import ScansionStack, build_stack
from aruuz.scansion.corrections import Status, load_corrections

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(ROOT / "data")


@pytest.mark.parametrize(
    ("language", "word", "roman", "code"),
    [
        ("Hindi", "پیاس", "pyās", "=-"),
        ("Hindi", "سنورنا", "sãvarnā", "-=x"),  # the noon has no weight
        ("Hindi", "سمجھنا", "samajhnā", "-=x"),  # jh is one letter
        ("Hindi", "مہنگا", "mahãgā", "--x"),  # nor here
        ("Urdu", "ڈھونڈوں", "ḍhūnḍū̃", "=x"),
        ("Urdu", "جانتا", "jāntā", "=-x"),  # a noon of the root counts
        ("Urdu", "گئی", "gaī", "-x"),
        ("Urdu", "گیارہ", "gyārah", "=x"),
        ("Persian", "خواب", "xwāb", "=-"),  # the waw is silent
        ("Persian", "خوش", "xwaš", "="),
        ("Persian", "خانہ", "xāna", "=x"),  # so is the he
        ("Persian", "دوست", "dōst", "=-"),
        ("Persian", "چاند", "čānd", "=-"),
        ("Persian", "رنگین", "rangin", ""),  # does not show its long vowel
        ("Arabic", "حق", "ḥaqq", "="),
        ("Arabic", "عربی", "ʕarabiyy", "--x"),
        ("Arabic", "شعر", "šiʕr", "=-"),
        ("Arabic", "تفضل", "tafaḍḍul", "-=="),
    ],
)
def test_weights_come_from_the_transliteration(
    language: str, word: str, roman: str, code: str
) -> None:
    weights, _ = propose_words.weights_of(roman, language, word)
    assert propose_words.glyphs(weights) == code


def test_a_tashdid_is_reported() -> None:
    assert propose_words.weights_of("tafaḍḍul", "Arabic", "تفضل")[1]
    assert not propose_words.weights_of("kitāb", "Arabic", "کتاب")[1]


def _extract(folder: Path, language: str, *entries: dict[str, object]) -> None:
    text = "".join(json.dumps(e, ensure_ascii=False) + "\n" for e in entries)
    (folder / f"{language}.jsonl").write_text(text, encoding="utf-8")


def _entry(word: str, pos: str, roman: str, raw: str) -> dict[str, object]:
    forms = [{"form": raw, "tags": ["canonical"]}, {"form": roman, "tags": ["romanization"]}]
    return {"word": word, "pos": pos, "forms": forms}


@pytest.fixture
def ledger(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    done = tmp_path / "corrections_done.yaml"
    done.write_text(
        '# decided\ncorrections:\n  - {word: وصف, weights: ["=-"], status: approved}\n',
        encoding="utf-8",
    )
    monkeypatch.setattr(propose_words, "DONE", done)
    path = tmp_path / "corrections.yaml"
    path.write_text(
        "# kept as it is\ncorrections:\n"
        '  - {word: توغل, weights: ["=="], status: rejected}  # by the user\n',
        encoding="utf-8",
    )
    return path


def test_only_unknown_words_get_a_row(
    stack: ScansionStack, tmp_path: Path, ledger: Path
) -> None:
    _extract(
        tmp_path,
        "Arabic",
        _entry("صعق", "noun", "ṣaʕq", "صَعْق"),
        _entry("توغل", "noun", "tawaḡḡul", "تَوَغُّل"),  # rejected before
        _entry("كتاب", "noun", "kitāb", "كِتَاب"),  # in the lexicon
        _entry("وعد", "verb", "waʕada", "وَعَدَ"),  # with its verbal endings
    )
    lines = ["صعق توغل کتاب وعد", "صعق دریا"]
    rows, _, _ = propose_words.propose(stack, tmp_path, lines, ledger)
    assert [(r.word, r.count, r.found[0].code) for r in rows] == [("صعق", 2, "=-")]


def test_a_row_is_added_with_its_source_and_nothing_else_changes(
    stack: ScansionStack, tmp_path: Path, ledger: Path
) -> None:
    before = ledger.read_text(encoding="utf-8")
    _extract(tmp_path, "Arabic", _entry("صعق", "noun", "ṣaʕq", "صَعْق"))
    rows, _, _ = propose_words.propose(stack, tmp_path, ["صعق"], ledger)
    assert ledger.read_text(encoding="utf-8") == before  # until it is told to write
    propose_words.write(ledger, rows)
    assert ledger.read_text(encoding="utf-8").startswith(before)
    old, new = load_corrections(ledger)
    assert old.status is Status.REJECTED
    assert new.status is Status.PROPOSED and new.source is not None
    assert (new.source.language, new.source.form) == ("Arabic", "صَعْق (ṣaʕq)")
    assert propose_words.propose(stack, tmp_path, ["صعق"], ledger)[0] == []


def test_it_writes_only_when_told(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    ledger = tmp_path / "corrections.yaml"
    shutil.copy(ROOT / "data" / "corrections.yaml", ledger)
    before = ledger.read_bytes()
    monkeypatch.setattr(propose_words, "LEDGER", ledger)
    _extract(tmp_path, "Arabic", _entry("قعقع", "noun", "qaʕqaʕ", "قَعْقَع"))
    poem = tmp_path / "poem.txt"
    poem.write_text("قعقع\n", encoding="utf-8")
    monkeypatch.setattr(sys, "argv", ["propose_words.py", str(tmp_path), "--text", str(poem)])
    propose_words.main()
    assert ledger.read_bytes() == before


def test_the_engine_never_imports_it() -> None:
    for path in (ROOT / "src").rglob("*.py"):
        assert "propose_words" not in path.read_text(encoding="utf-8").replace(
            "scripts/propose_words.py", ""
        ), path
