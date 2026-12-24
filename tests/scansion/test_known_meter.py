"""Readings that are tried only to bring a line into the known meter of its poem."""

from __future__ import annotations

import json
import re
from collections.abc import Iterator
from pathlib import Path

import pytest

from aruuz.core import LicenseKind, ScanResult, ScoringConfig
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
