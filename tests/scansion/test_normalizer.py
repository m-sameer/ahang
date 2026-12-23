"""Normalizer: legacy-observable tokens (C-9) with exact raw CharSpans."""

from __future__ import annotations

from typing import Any

import pytest

from aruuz.core import NormalizedLine, Normalizer
from aruuz.scansion.letters import strip_marks
from aruuz.scansion.normalizer import UrduNormalizer

N = UrduNormalizer()


def slices(line: NormalizedLine) -> list[str]:
    return [line.raw[w.span.start : w.span.end] for w in line.words]


def test_implements_the_port() -> None:
    assert isinstance(N, Normalizer)


def test_trailing_takhallus_mark_is_outside_the_span() -> None:
    line = N.normalize("ہے خمارؔ")
    assert [w.surface for w in line.words] == ["ہے", "خمار"]
    assert slices(line) == ["ہے", "خمار"]


def test_punctuation_and_repeated_spaces_do_not_shift_spans() -> None:
    raw = "  «دم»،  اندھیرے   میں!  ".replace("«", '"').replace("»", '"')
    line = N.normalize(raw)
    assert slices(line) == ["دم", "اندھیرے", "میں"]
    assert line.raw == raw
    assert line.text == "دم اندھیرے میں"


def test_zero_width_char_inside_a_word_stays_inside_its_span() -> None:
    raw = "بے\u200cخودی میں"
    line = N.normalize(raw)
    assert line.words[0].surface == "بےخودی"
    assert slices(line)[0] == "بے\u200cخودی"
    assert slices(line)[1] == "میں"


@pytest.mark.parametrize(
    ("raw", "surface"),
    [
        ("ا\u0653پ", "آپ"),  # alif + madd -> alif madd
        ("قطرۂ", "قطرہ\u0654"),  # heh goal with hamza -> heh + izafat hamza
        ("کوئ", "کوی\u0654"),  # word-final hamza-ye
    ],
)
def test_canonical_forms_keep_the_raw_span(raw: str, surface: str) -> None:
    line = N.normalize(f"وہ {raw} تھا")
    assert line.words[1].surface == surface
    assert slices(line)[1] == raw


def test_nasal_coda_split_gives_adjacent_spans() -> None:
    line = N.normalize("وہ جھانکتے ہیں")
    assert [w.surface for w in line.words] == ["وہ", "جھانک", "تے", "ہیں"]
    assert slices(line) == ["وہ", "جھانک", "تے", "ہیں"]
    assert line.words[1].span.end == line.words[2].span.start


def test_nasal_split_never_detaches_an_izafat() -> None:
    # Legacy splits بانگِ into بانگ + a bare kasra and drops it (C-15).
    line = N.normalize("بانگِ تسلّی")
    assert line.words[0].surface == "بانگِ"
    assert slices(line)[0] == "بانگِ"


def test_diacritics_are_flagged() -> None:
    line = N.normalize("وصالِ یار")
    assert [w.has_diacritics for w in line.words] == [True, False]


@pytest.mark.parametrize("raw", ["", "   ", "،۔؟"])
def test_wordless_input_gives_no_words(raw: str) -> None:
    line = N.normalize(raw)
    assert line.words == ()
    assert line.raw == raw


def test_spans_are_ordered_and_in_bounds_over_the_corpus(baseline: list[dict[str, Any]]) -> None:
    for row in baseline:
        line = N.normalize(row["raw"])
        cursor = 0
        for w in line.words:
            assert cursor <= w.span.start < w.span.end <= len(line.raw), row["key"]
            cursor = w.span.end
            # re-normalizing the raw slice reproduces the token
            again = N.normalize(line.raw[w.span.start : w.span.end])
            assert "".join(t.surface for t in again.words) == w.surface, row["key"]


def test_detached_diacritic_is_not_a_word() -> None:
    line = N.normalize("نغمہ \u0650 غم")
    assert [w.surface for w in line.words] == ["نغمہ", "غم"]


def test_tokens_match_the_legacy_engine_over_the_corpus(baseline: list[dict[str, Any]]) -> None:
    # The baseline omits words that lost all their weight (e.g. و after atf),
    # so legacy tokens must appear in order, and nearly always completely.
    equal = 0
    for row in baseline:
        ours = [strip_marks(w.surface) for w in N.normalize(row["raw"]).words]
        legacy = [strip_marks(w["w"]) for w in row["candidates"][0]["words"]]
        remaining = iter(ours)
        assert all(tok in remaining for tok in legacy), row["key"]
        equal += ours == legacy
    assert equal / len(baseline) > 0.98
