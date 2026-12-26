"""Normalizer: legacy-observable tokens (C-9) with exact raw CharSpans."""

from __future__ import annotations

import unicodedata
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
        ("بندۀ", "بندہ\u0654"),  # U+06C0, the other spelling of heh + izafat (C-16)
        ("اﷲ", "اللہ"),  # one-code-point ligature (C-16)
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


def test_nasal_split_keeps_the_aspirate_with_its_stop() -> None:
    # Legacy gives آنک + a bare ھ, which then counts as a short syllable (C-15).
    assert [w.surface for w in N.normalize("آنکھ").words] == ["آنکھ"]
    assert [w.surface for w in N.normalize("باندھنا").words] == ["باندھ", "نا"]


def test_nasal_split_leaves_other_noons_alone() -> None:
    # An opening alif only carries a short vowel, so this noon is a full letter.
    for word in ("انجمن", "انگشت", "انجم", "اندر"):
        assert [w.surface for w in N.normalize(word).words] == [word]
    # One letter alone is no syllable: aan-gan, not aang + n.
    assert [w.surface for w in N.normalize("آنگن").words] == ["آنگن"]
    assert [w.surface for w in N.normalize("چاندنی").words] == ["چاند", "نی"]


def test_curly_quotes_and_honorifics_are_punctuation() -> None:
    line = N.normalize("“نبیؐ”")
    assert [w.surface for w in line.words] == ["نبی"]
    assert slices(line) == ["نبی"]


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
    # Rows with input the legacy cleaner does not know (C-16) are out of scope;
    # the rest may differ only through a split nasal coda (C-15) or because the
    # baseline omits words that lost all their weight (e.g. و after atf).
    # Legacy also cuts انجمن and آنگن, which we keep whole (C-20).
    compared = equal = 0
    for row in baseline:
        if not set("ۀﷲ“”«»\u0610").isdisjoint(row["raw"]):
            continue
        ours = [strip_marks(w.surface) for w in N.normalize(row["raw"]).words]
        legacy = [strip_marks(w["w"]) for w in row["candidates"][0]["words"]]
        compared += 1
        equal += ours == legacy
    assert compared > 16_000
    assert equal / compared > 0.97


# --- one form for each letter ------------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "surface"),
    [
        ("يہ", "یہ"),  # arabic yeh
        ("موسى", "موسی"),  # alif maqsura
        ("كون", "کون"),  # arabic kaf
        ("وه", "وہ"),  # arabic heh
        ("وە", "وہ"),  # ae
        ("كعبة", "کعبۃ"),  # teh marbuta
        ("جلوۂ", "جلوہ\u0654"),
        ("جلوه\u0654", "جلوہ\u0654"),
        ("مۓ", "مئے"),  # one letter for ئے, whole or in two
        ("رشتہ\u0674", "رشتہ\u0654"),  # high hamza typed for the izafat
        ("قسـمت", "قسمت"),  # tatweel
        ("\u200fدل\u200e", "دل"),  # direction marks
        ("ﺩﻝ", "دل"),  # presentation forms
        ("\u064eبرے", "برے"),  # a mark with no letter to stand on
    ],
)
def test_letters_have_one_form(raw: str, surface: str) -> None:
    line = N.normalize(f"وہ {raw} تھا")
    assert [w.surface for w in line.words] == ["وہ", surface, "تھا"]


@pytest.mark.parametrize("word", ["آئینہ", "کوئی", "جاؤ", "شوخیٔ", "تأمل", "بندۂ", "گئے", "آؤں"])
def test_a_decomposed_word_is_the_same_word(word: str) -> None:
    whole = N.normalize(f"وہ {word} تھا")
    apart = N.normalize(f"وہ {unicodedata.normalize('NFD', word)} تھا")
    assert [w.surface for w in apart.words] == [w.surface for w in whole.words]
    # and its span still covers every raw character of it
    assert slices(apart)[1] == unicodedata.normalize("NFD", word)
