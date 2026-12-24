"""Readings that are tried only to bring a line into the known meter of its poem."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from aruuz.core import LicenseKind, MeterCategory, ScanResult, ScoringConfig
from aruuz.scansion.compose import ScansionStack, build_stack
from aruuz.scansion.registry import TrieNode
from aruuz.scansion.taqti import split_feet

ROOT = Path(__file__).resolve().parents[2]
CONFIG = ScoringConfig()
HINDI = "hindi_mutaqarib_musamman_mudaaf"
HINDI_32 = "hindi_mutaqarib_athram_maqbuz_mahzuf_mudaaf"


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(ROOT / "data")


def ghazal(poet: str, number: str) -> list[str]:
    golden = ROOT / "tests" / "golden" / "pritchett.jsonl"
    rows = map(json.loads, golden.read_text(encoding="utf-8").splitlines())
    return [r["raw"] for r in rows if r["key"].startswith(f"{poet}|{number}.")]


def in_ghazal(stack: ScansionStack, poet: str, number: str, text: str) -> ScanResult:
    lines = ghazal(poet, number)
    return stack.engine.scan_lines(lines, CONFIG)[lines.index(text)]


def weights_of(result: ScanResult, surface: str) -> tuple[int, ...]:
    assert result.dominant is not None
    at = [w.surface for w in result.line.words].index(surface)
    return result.dominant.word_weights[at]


# --- بہ is the preposition ba, or bah: "flow", or Persian "better"


@pytest.mark.parametrize(
    ("number", "text", "slug"),
    [
        ("0020", "گل شرم سے بہ جائے گا گلشن میں ہو کر آب سا", "rajaz_musamman_salim"),
        ("0041", "خون ہو بہ سب آپھی گیا عشقِ حسن و جمال کیا", HINDI),
        ("0064", "بہا تو خون ہو آنکھوں کی راہ بہ نکلا", "mujtathth_musamman_makhbun_mahzuf"),
        ("0254", "بہ بھی گیا بدن کا سب گوشت ہو کے پانی", "mudari_musamman_akhrab"),
    ],
)
def test_bah_is_long_where_the_poem_asks_for_it(
    stack: ScansionStack, number: str, text: str, slug: str
) -> None:
    assert stack.engine.scan(text, CONFIG).dominant is None
    result = in_ghazal(stack, "mir", number, text)
    assert result.dominant is not None
    assert result.dominant.meter.slug == slug
    assert weights_of(result, "بہ") == (2,)


def test_the_preposition_stays_short(stack: ScansionStack) -> None:
    text = "نشہ بہ اندازۂ خمار نہیں ہے"
    result = stack.engine.scan(text, CONFIG)
    assert result.dominant is not None
    assert result.dominant.meter.slug == "munsarih_musamman_matwi_manhur"


# --- رو is always long, but ro, "weep", may be shortened


def test_ro_is_short_where_the_poem_asks_for_it(stack: ScansionStack) -> None:
    text = "زرد رو شہر میں پھریے گا گلیوں میں نے گل چنیے گا"
    assert stack.engine.scan(text, CONFIG).dominant is None
    result = in_ghazal(stack, "mir", "1791", text)
    assert result.dominant is not None
    assert result.dominant.meter.slug == HINDI


@pytest.mark.parametrize(
    ("text", "slug"),
    [
        ("عہدِ جوانی رو رو کاٹا پیری میں لیں آنکھیں موند", HINDI),
        ("پھریے کب تک شہر میں اب سوئے صحرا رو کیا", "ramal_musamman_mahzuf"),
    ],
)
def test_ro_stays_long_in_a_line_alone(stack: ScansionStack, text: str, slug: str) -> None:
    result = stack.engine.scan(text, CONFIG)
    assert result.dominant is not None
    assert result.dominant.meter.slug == slug


# --- علی الرغم: a-lar-raghm


@pytest.mark.parametrize(
    ("text", "slug", "weights"),
    [
        ("علی الرغمِ دشمن شہیدِ وفا ہوں", "mutaqarib_musamman_salim", (1, 2, 2, 1)),
        ("وہ درد ناک علی الرغم بے قرار رہا", "mujtathth_musamman_makhbun_mahzuf", (1, 2, 2, 1)),
    ],
)
def test_the_article_joins_ala_to_raghm(
    stack: ScansionStack, text: str, slug: str, weights: tuple[int, ...]
) -> None:
    result = stack.engine.scan(text, CONFIG)
    assert result.dominant is not None
    assert result.dominant.meter.slug == slug
    at = [w.surface for w in result.line.words].index("علی")
    assert sum(result.dominant.word_weights[at : at + 2], ()) == weights
    assert LicenseKind.AL_PREFIX_ABSORPTION in {u.kind for u in result.dominant.licenses}


# --- short-long-short for a foot of the Hindi meter

JAHAN = "دائر سائر ہے یہ جہاں میں جہاں تہاں متصرف ہے"


def _sequences(node: TrieNode, head: tuple[int, ...] = ()) -> Iterator[tuple[int, ...]]:
    if any(not e.overlong_final for e in node.endings):
        yield head
    for weight, child in node.children.items():
        yield from _sequences(child, (*head, weight))


def test_the_syncopated_forms_keep_the_beats(stack: ScansionStack) -> None:
    root = stack.registry.rare_trie(HINDI)
    assert root is not None
    found = list(_sequences(root))
    assert found
    for weights in found:
        code = "".join("x-="[w] for w in weights)
        assert sum(weights) == 30
        assert "---" not in code
        assert code.endswith("=")
        assert re.fullmatch(r"(=|--|-=-)+", code)  # a pair of shorts, one long apart at most


def test_only_a_meter_that_declares_it_has_syncopated_forms(stack: ScansionStack) -> None:
    assert [m.slug for m in stack.registry.meters() if stack.registry.rare_trie(m.slug)] == [HINDI]


def test_a_line_alone_is_not_syncopated(stack: ScansionStack) -> None:
    assert stack.engine.scan(JAHAN, CONFIG).dominant is None


def test_a_line_of_a_hindi_ghazal_may_be_syncopated(stack: ScansionStack) -> None:
    dominant = in_ghazal(stack, "mir", "1658", JAHAN).dominant
    assert dominant is not None
    assert dominant.meter.slug == HINDI
    feet = split_feet(dominant, stack.registry.rukn_weights)
    assert (1, 2, 1) in feet
    assert sum(sum(feet, ())) == 30


def test_it_does_not_enter_a_ghazal_in_another_meter(stack: ScansionStack) -> None:
    others = ghazal("mir", "0020")
    result = stack.engine.scan_lines([*others, JAHAN], CONFIG)[-1]
    assert result.dominant is None


# --- کوئی is ko-ii; only a known meter may contract it to one syllable (koy)


@pytest.mark.parametrize(
    ("number", "text", "slug"),
    [
        ("1701", "تدبیر کوئی بتاوے جو آپ کو سنبھالیں", "mudari_musamman_akhrab"),
        ("0003", "نکلے ہے چشمہ جو کوئی جوش زناں پانی کا", "ramal_musamman_makhbun_mahzuf"),
    ],
)
def test_koi_is_one_syllable_where_the_poem_asks_for_it(
    stack: ScansionStack, number: str, text: str, slug: str
) -> None:
    result = in_ghazal(stack, "mir", number, text)
    assert result.dominant is not None
    assert result.dominant.meter.slug == slug
    assert weights_of(result, "کوئی") == (2,)


def test_koi_alone_has_two_syllables(stack: ScansionStack) -> None:
    (reading,) = stack.engine.scan("کوئی", CONFIG).readings
    assert (reading.weights, reading.alternatives) == ((0, 0), ())


# --- the gate: a line that fits nothing, or only a meter that counts beats


def test_a_line_that_fits_only_a_free_count_meter_may_join_its_poem(stack: ScansionStack) -> None:
    text = "تخفیفے ٹک لٹ پٹے باندھو ساختہ ہی مدھ ماتے رہو"
    alone = stack.engine.scan(text, CONFIG).dominant
    assert alone is not None
    assert alone.meter.category is MeterCategory.ZAMZAMA
    dominant = in_ghazal(stack, "mir", "1706", text).dominant
    assert dominant is not None
    assert dominant.meter.slug == HINDI


def test_a_line_in_another_classical_meter_is_left_alone(stack: ScansionStack) -> None:
    """A poem may change its meter: a rare reading must not undo that."""
    text = "کوئی بھیجیو ظالم کہ تسلی تو کر آوے"  # fits hazaj ashtar as it stands
    dominant = in_ghazal(stack, "mir", "0508", text).dominant
    assert dominant is not None
    assert dominant.meter.slug == "hazaj_musamman_ashtar"


# --- a poem that fits two classical meters equally well


@pytest.mark.parametrize(
    ("number", "slug"),
    [
        ("0367", "khafif_musaddas_makhbun_mahzuf"),
        ("0534", "ramal_musamman_makhbun_mahzuf"),
        ("0864", "ramal_musamman_makhbun_mahzuf"),
        ("1263", "rajaz_musamman_salim"),
        ("1362", "ramal_musamman_mahzuf"),
        ("1529", "khafif_musaddas_makhbun_mahzuf"),
        ("1766", "ramal_musaddas_mahzuf"),
    ],
)
def test_a_tie_goes_to_a_canonical_meter(stack: ScansionStack, number: str, slug: str) -> None:
    results = stack.engine.scan_lines(ghazal("mir", number), CONFIG)
    assert {r.dominant.meter.slug for r in results if r.dominant} == {slug}


def test_only_classical_meters_are_canonical(stack: ScansionStack) -> None:
    canonical = {m.slug: m.category for m in stack.registry.meters()
                 if m.slug in stack.registry.canonical}
    assert canonical
    assert set(canonical.values()) == {MeterCategory.REGULAR}


@pytest.mark.parametrize("number", ["0391", "0393", "1743", "1755"])
def test_a_hindi_ghazal_keeps_its_meter(stack: ScansionStack, number: str) -> None:
    results = stack.engine.scan_lines(ghazal("mir", number), CONFIG)
    found = [r.dominant.meter.slug for r in results if r.dominant]
    assert set(found) == {HINDI}
