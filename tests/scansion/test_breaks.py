"""Where a broken line breaks: the fewest neighbouring words that must change."""

from __future__ import annotations

from pathlib import Path

import pytest

from aruuz.core import ScanResult, ScoringConfig
from aruuz.scansion.breaks import Place, shortest_breaks
from aruuz.scansion.compose import ScansionStack, build_stack
from aruuz.scansion.licenses import Option

CONFIG = ScoringConfig()
METER = (2, 1, 2, 2, 2, 1, 2)
RAMAL = "ramal_musamman_mahzuf"
POEM = [
    "نقش فریادی ہے کس کی شوخیِ تحریر کا",
    "کاغذی ہے پیرہن ہر پیکرِ تصویر کا",
    "جذبۂ بے اختیارِ شوق دیکھا چاہیے",
    "سینۂ شمشیر سے باہر ہے دم شمشیر کا",
]


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(Path(__file__).resolve().parents[2] / "data")


def words(*weights: tuple[int, ...]) -> list[list[Option]]:
    return [[Option(w)] for w in weights]


def test_a_missing_word_is_a_gap() -> None:
    line = words((2, 1), (2, 2), (1, 2))  # a long is missing before the last word
    assert Place(0, 1, 2, 4, 5) in shortest_breaks(line, METER)
    assert all(place.words == 0 for place in shortest_breaks(line, METER))


def test_a_word_too_many_is_one_word() -> None:
    line = words((2, 1), (2, 2), (1, 1), (2,), (1, 2))
    assert shortest_breaks(line, METER) == [Place(1, 2, 2, 4, 4)]


def test_two_words_swapped_are_one_break() -> None:
    line = words((2, 1), (2,), (1, 2), (2, 2))  # the last two should change places
    (place, *_) = shortest_breaks(line, METER)
    assert (place.words, place.first) == (2, 2)


def test_a_line_with_two_faults_has_no_single_break() -> None:
    line = words((1, 1), (2,), (2,), (2,), (2,), (1, 1, 1))
    assert shortest_breaks(line, METER) == []


def test_only_a_draft_may_lack_its_whole_end() -> None:
    line = words((2, 1))
    assert shortest_breaks(line, METER, drafting=True) == [Place(0, 5, 1, 2, 7)]
    assert all(place.words for place in shortest_breaks(line, METER))


def test_joined_words_are_not_parted() -> None:
    line = [[Option((2, 1), joins_next=True)], [Option((2, 2), is_joined=True)], *words((1, 2))]
    assert all(place.first != 1 for place in shortest_breaks(line, METER))


def _blamed(result: ScanResult) -> set[str]:
    return {result.line.words[d.word_index].surface for d in result.candidates[0].divergences}


def test_a_word_put_in_is_the_only_one_blamed(stack: ScansionStack) -> None:
    poem = [*POEM[:3], "سینۂ شمشیر سے بہت باہر ہے دم شمشیر کا"]
    result = stack.engine.scan_lines(poem, CONFIG)[3]
    assert result.dominant is None
    assert len(_blamed(result)) == 1


def test_a_broken_line_is_held_against_its_poem(stack: ScansionStack) -> None:
    """Alone the nearest meter leads; in a poem the poem's own does, whatever is nearer."""
    for number in range(len(POEM)):
        kept = POEM[number].split()
        for i in range(1, len(kept) - 1):
            poem = [*POEM]
            poem[number] = " ".join(kept[:i] + kept[i + 1 :])
            result = stack.engine.scan_lines(poem, CONFIG)[number]
            if result.dominant is None:
                assert result.candidates[0].meter.slug == RAMAL
                assert result.candidates[0].divergences
                slugs = [c.meter.slug for c in result.candidates]
                assert len(slugs) == len(set(slugs)) <= CONFIG.top_k
                assert [c.rank for c in result.candidates] == [*range(1, len(slugs) + 1)]


INSERTED = "سینۂ شمشیر سے بہت باہر ہے دم شمشیر کا"


def test_every_equal_place_is_listed(stack: ScansionStack) -> None:
    result = stack.engine.scan_lines([*POEM[:3], INSERTED], CONFIG)[3]
    near = result.candidates[0]
    added = [w.surface for w in result.line.words].index("بہت")
    assert added in {b.first for b in near.breaks if b.words == 1}
    assert list(near.breaks) == sorted(near.breaks, key=lambda b: (b.first, b.words))
    # The one the divergences show is the last of them.
    assert {d.word_index for d in near.divergences} == {near.breaks[-1].first}


def test_a_line_that_fits_has_no_breaks(stack: ScansionStack) -> None:
    for result in stack.engine.scan_lines(POEM, CONFIG):
        assert result.dominant is not None
        assert result.dominant.breaks == ()
        assert result.departure is None


def test_a_line_in_another_meter_says_where_it_leaves_the_poem(stack: ScansionStack) -> None:
    alone = stack.engine.scan("ہزاروں خواہشیں ایسی کہ ہر خواہش پہ دم نکلے", CONFIG)
    assert alone.departure is None
    result = stack.engine.scan_lines([*POEM, alone.line.raw], CONFIG)[4]
    assert result.dominant is not None
    assert result.dominant.meter.slug == "hazaj_musamman_salim"
    assert result.departure is not None
    assert result.departure.meter.slug == RAMAL
    assert result.departure.divergences
