"""Waw-e-atf after a vowel, grafting after a sounded he, and the uncounted
hamza syllable at the end of a line."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from aruuz.core import (
    LicenseKind,
    Meter,
    MeterCandidate,
    MeterCategory,
    ScanResult,
    ScoringConfig,
)
from aruuz.scansion.compose import ScansionStack, build_stack
from aruuz.scansion.engine import _poem_dominant  # pyright: ignore[reportPrivateUsage]
from aruuz.scansion.licenses import Option, load_license_rules, word_options

DATA = Path(__file__).resolve().parents[2] / "data"
CONFIG = ScoringConfig(top_k=60)


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(DATA)


def options(stack: ScansionStack, text: str) -> tuple[tuple[Option, ...], ...]:
    result = stack.engine.scan(text, CONFIG)
    return word_options(result.line, result.readings, load_license_rules(DATA))


def weights(found: tuple[Option, ...]) -> set[tuple[int, ...]]:
    return {o.weights for o in found}


def fits(result: ScanResult) -> set[str]:
    return {c.meter.slug for c in result.candidates if not c.divergences}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("سیمابی و دل", {(2, 2, 1, 0), (2, 2, 2, 0)}),  # sii-maa-bi-yo, sii-maa-bii o
        ("صحرا و دل", {(2, 2, 0)}),  # the alif stays long
        ("ابرو و دل", {(2, 1, 0), (2, 2, 0)}),
        ("مے و ساغر", {(1, 0)}),  # ma-yo: the y of مے is a consonant
        ("سعی و کشش", {(2, 0)}),  # sa'-yo
        ("نای و نوش", {(2, 0)}),
        ("جلوہ و دل", {(2, 1, 0)}),  # as before
        ("درد و غم", {(2, 0)}),
    ],
)
def test_waw_after_a_vowel(
    stack: ScansionStack, text: str, expected: set[tuple[int, ...]]
) -> None:
    word, waw, _ = options(stack, text)
    assert weights(word) == expected
    assert weights(waw) == {()}
    assert all(o.licenses[-1].kind is LicenseKind.WAW_E_ATF for o in word)


@pytest.mark.parametrize(
    ("line", "slug"),
    [
        ("گوشہا سیمابی و دل بے قرارِ نغمہ ہے", "ramal_musamman_mahzuf"),
        ("کیا ہے گر بد نامی و حالت تباہی بھی نہ ہو", "ramal_musamman_mahzuf"),
        ("تری ابرو و تیغِ تیز تو ہمدم ہیں یہ دونوں", "hazaj_musamman_salim"),
        ("زنہار اگر تمہیں ہوسِ نای و نوش ہے", "mudari_musamman_akhrab_makfuf_mahzuf"),
        # the waw may stay a short syllable of its own
        ("دل مدعی و دیدہ بنا مدعیٰ علیہ", "mudari_musamman_akhrab_makfuf_mahzuf"),
        ("ہے تند و تیز اس کی نگاہ اس طرف ہنوز", "mudari_musamman_akhrab_makfuf_mahzuf"),
        ("فرطِ گریہ سے ہوا میر تباہ اپنا جہاز", "ramal_musamman_makhbun_mahzuf"),
        ("دھوتا ہوں جب میں پینے کو اس سیم تن کے پاؤں", "mudari_musamman_akhrab_makfuf_mahzuf"),
        ("وہ نالہ دل میں خس کے برابر جگہ نہ پائے", "mudari_musamman_akhrab_makfuf_mahzuf"),
    ],
)
def test_lines_that_broke_there(stack: ScansionStack, line: str, slug: str) -> None:
    assert slug in fits(stack.engine.scan(line, CONFIG))


@pytest.mark.parametrize(
    "line",
    [
        "گوشہا سیمابی و غم بے قرارِ دل نغمہ ہے",
        "ہے تند و تیز اس کی نگاہ طرف ہنوز",
        "دھوتا ہوں جب میں پینے کو اس سیم تن کے پاؤں سے",
    ],
)
def test_a_broken_line_stays_broken(stack: ScansionStack, line: str) -> None:
    assert not fits(stack.engine.scan(line, CONFIG)) & {
        "ramal_musamman_mahzuf",
        "mudari_musamman_akhrab_makfuf_mahzuf",
    }


def test_only_a_sounded_he_is_grafted(stack: ScansionStack) -> None:
    assert (1, 2) in weights(options(stack, "نگاہ اس")[0])
    silent = options(stack, "جلوہ اس")[0]
    assert all(LicenseKind.WORD_GRAFTING not in {u.kind for u in o.licenses} for o in silent)


def test_the_hamza_syllable_is_uncounted_only_at_the_end(stack: ScansionStack) -> None:
    assert (2, 1) in weights(options(stack, "کے پاؤں")[1])
    assert (2, 1) not in weights(options(stack, "پاؤں کے")[0])
    assert (2, 1) not in weights(options(stack, "یہ جلوہ")[1])


def test_a_short_before_the_break_of_mudari_akhrab(stack: ScansionStack) -> None:
    line = "اس آئنے کے مانند زنگار جس کو کھاوے"
    assert "mudari_musamman_akhrab" in fits(stack.engine.scan(line, CONFIG))
    poem = [
        "پیغامِ غم جگر کا گلزار تک نہ پہنچا",
        "نالہ مرا چمن کی دیوار تک نہ پہنچا",
        line,
        "کام اپنا اس کے غم میں دیدار تک نہ پہنچا",
    ]
    found = [r.dominant for r in stack.engine.scan_lines(poem, CONFIG)]
    assert {d.meter.slug for d in found if d} == {"mudari_musamman_akhrab"}
    assert all(found)


def test_the_thirty_beat_hindi_meter_comes_first(stack: ScansionStack) -> None:
    poem = [
        "دل بھی بھرا رہتا ہے میرا جی بھی رندھا کچھ جاتا ہے",
        "کیا جانوں میں روؤں گا کیسا دریا چڑھتا آتا ہے",
    ]
    for result in stack.engine.scan_lines(poem, CONFIG):
        assert result.dominant is not None
        assert result.dominant.meter.slug == "hindi_mutaqarib_musamman_mudaaf"


AI = "یہ احتیاج تجھی تک اے یار لایا ہوں"  # tu-jhii ta-kai yaar
MUJTASS = "mujtathth_musamman_makhbun_mahzuf"


def test_ai_is_short_only_to_reach_the_meter_of_its_poem(stack: ScansionStack) -> None:
    golden = Path(__file__).resolve().parents[1] / "golden" / "pritchett.jsonl"
    rows = map(json.loads, golden.read_text(encoding="utf-8").splitlines())
    poem = [row["raw"] for row in rows if row["key"].startswith("mir|0313.")]
    assert AI in poem
    assert stack.engine.scan(AI, CONFIG).dominant is None
    result = stack.engine.scan_lines(poem, CONFIG)[poem.index(AI)]
    assert result.dominant is not None
    assert result.dominant.meter.slug == MUJTASS
    (used,) = [u for u in result.dominant.licenses if u.word_index == 4]
    assert used.kind is LicenseKind.FINAL_VOWEL_WEAKENING


def _poem(slug: str, category: MeterCategory, fits: int, of: int) -> list[list[MeterCandidate]]:
    """``of`` lines that all fit zamzama, of which ``fits`` also fit another meter."""

    def candidate(slug: str, category: MeterCategory, rank: int) -> MeterCandidate:
        meter = Meter(slug, slug, slug, ("a",), (2,), (1,), category)
        return MeterCandidate(meter, rank, 1.0, ("a",), 1, 1)

    free = candidate("zamzama", MeterCategory.ZAMZAMA, 1)
    return [[free, candidate(slug, category, 2)] if n < fits else [free] for n in range(of)]


@pytest.mark.parametrize(("fits", "expected"), [(4, "hazaj"), (3, "hazaj"), (2, "zamzama")])
def test_a_classical_meter_leads_a_poem_that_mostly_fits_it(fits: int, expected: str) -> None:
    ranked = _poem("hazaj", MeterCategory.REGULAR, fits, 4)
    assert _poem_dominant(ranked, ScoringConfig()) == expected


def test_the_share_is_a_setting() -> None:
    ranked = _poem("hazaj", MeterCategory.REGULAR, 3, 4)
    assert _poem_dominant(ranked, ScoringConfig(poem_regular_share=0.9)) == "zamzama"
    # one free-count meter has no such claim over another
    ranked = _poem("hindi", MeterCategory.HINDI, 3, 4)
    assert _poem_dominant(ranked, ScoringConfig()) == "zamzama"


@pytest.mark.parametrize("word", ["آہ", "نگاہ", "راہ"])
def test_a_sounded_he_joins_an_alif_after_either_alif(stack: ScansionStack, word: str) -> None:
    result = stack.engine.scan(f"{word} اس سے", CONFIG)
    options = word_options(result.line, result.readings, load_license_rules(DATA))
    grafted = [o for o in options[0] if LicenseKind.WORD_GRAFTING in {u.kind for u in o.licenses}]
    assert grafted


def test_the_he_of_aah_is_carried_over(stack: ScansionStack) -> None:
    result = stack.engine.scan("بے اختیار شاید آہ اس سے کھنچ گئی ہو", CONFIG)  # aa-hus-se
    assert result.dominant is not None
    assert result.dominant.meter.slug == "mudari_musamman_akhrab"
