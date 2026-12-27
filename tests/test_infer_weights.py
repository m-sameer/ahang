"""The offline script that infers the weights of unknown words from the meter."""

from __future__ import annotations

import json
from collections.abc import Collection
from dataclasses import replace
from pathlib import Path

import infer_weights
import pytest
from infer_weights import Expander, Poem, Residue, Sighting, Tier, judge, poems_in, solve

from aruuz.core import LexiconEntry, ScoringConfig, legacy_glyph_to_weight
from aruuz.scansion.compose import ScansionStack, build_stack
from aruuz.scansion.lexicon import SqliteLexicon
from aruuz.scansion.normalizer import UrduNormalizer

DATA = Path(__file__).resolve().parents[1] / "data"
RAMAL = "ramal_musamman_mahzuf"  # فاعلاتن فاعلاتن فاعلاتن فاعلن
# made-up words, so that neither the dictionary nor a rule for its roots knows them
CLEAN = "نقش زرغامی ہے کس کی شوخیِ تحریر کا"  # in place of فریادی, ==x
SURE = (
    "کاغذی ہے پیرہن ہر پیکرِ تصویر کا",
    "صبح کرنا شام کا لانا ہے جوئے شیر کا",
    "سینۂ شمشیر سے باہر ہے دم شمشیر کا",
    "مدعا عنقا ہے اپنے عالمِ تقریر کا",
)


class _Without(SqliteLexicon):
    def __init__(self, words: Collection[str]) -> None:
        super().__init__(DATA / "aruuz_nigar.db")
        self._words = words

    def lookup(self, surface: str) -> LexiconEntry | None:
        return None if surface in self._words else super().lookup(surface)


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(DATA)


def w(code: str) -> tuple[int, ...]:
    return tuple(map(legacy_glyph_to_weight, code))


def residue(stack: ScansionStack, text: str, word: str, slug: str = RAMAL) -> Residue:
    line = UrduNormalizer().normalize(text)
    (index,) = [i for i, each in enumerate(line.words) if each.surface.startswith(word)]
    readings = stack.scanner.read(line, stack.lexicon)
    target = stack.matcher.target([slug])
    return solve(stack, line, readings, index, target, ScoringConfig())


def seen(*lines: str, poem: str = "p", is_spelled: bool = True) -> list[Sighting]:
    """Each line as the weights that it leaves the word, such as ``"= =-"``."""
    return [
        Sighting(f"{poem}{i}", text, f"{poem}{i}", Residue(tuple(map(w, text.split())), is_spelled))
        for i, text in enumerate(lines)
    ]


# --- one line


def test_one_unknown_word_gets_what_the_meter_leaves(stack: ScansionStack) -> None:
    assert residue(stack, CLEAN, "زرغامی") == Residue((w("==x"),))


@pytest.mark.parametrize(
    ("text", "word", "code"),
    [
        (SURE[0], "پیرہن", "=-="),
        ("جذبۂ بے اختیارِ شوق دیکھا چاہیے", "اختیار", "=-=-"),  # with its izafat, written as a zer
        (SURE[1], "صبح", "=-"),  # first
        ("آگہی دامِ شنیدن جس قدر چاہے بچھائے", "شنیدن", "-=="),
    ],
)
def test_a_known_word_is_found_again(stack: ScansionStack, text: str, word: str, code: str) -> None:
    assert residue(stack, text, word).weights == (w(code),)


def test_the_izafat_of_the_word_is_not_part_of_it(stack: ScansionStack) -> None:
    """In the line it is =-- or =-=: the zer adds a syllable, which the engine takes off."""
    assert residue(stack, "سینۂ شمشیر سے باہر ہے دم شمشیر کا", "باہر").weights == (w("=="),)
    assert residue(stack, "آگہی دامِ شنیدن جس قدر چاہے بچھائے", "دام").weights == (w("=-"),)


def test_wisal_may_leave_a_word_two_weights(stack: ScansionStack) -> None:
    """Its last consonant may have gone to the alif after it, and the meter cannot tell."""
    left = residue(stack, "آرد آٹا اور غلّہ ہے اناج", "آرد", "ramal_musaddas_mahzuf")
    assert set(left.weights) == {w("=-"), w("==")}


def test_a_long_in_place_of_two_shorts_leaves_two_weights(stack: ScansionStack) -> None:
    """This meter ends in either, and so may the word."""
    text = "چراغِ مُصطفوی سے شرارِ بُولہبی"
    left = residue(stack, text, "بُولہبی", "mujtathth_musamman_makhbun_mahzuf")
    assert set(left.weights) == {w("=--x"), w("==x")}


def test_what_stays_open_is_never_sure(stack: ScansionStack) -> None:
    left = residue(stack, "آرد آٹا اور غلّہ ہے اناج", "آرد", "ramal_musaddas_mahzuf")
    found = judge("آرد", [Sighting(f"p{i}", str(i), str(i), left) for i in range(9)])
    assert found is not None and found.tier is Tier.LOW


def test_a_line_that_cannot_be_mended_by_the_word_says_nothing(stack: ScansionStack) -> None:
    assert residue(stack, "عشق سے طبیعت نے زیست کا مزا پایا", "زیست").weights == ()


def test_a_weight_that_the_letters_do_not_allow_is_marked(stack: ScansionStack) -> None:
    assert residue(stack, "مدعا عنقا ہے اپنے عالمِ تقریر کا", "مدعا") == Residue((w("=-x"),), False)


# --- the end of a line


def test_the_extra_short_at_the_end_belongs_to_the_word(stack: ScansionStack) -> None:
    """پوچھ is =-, though the meter has only = there."""
    assert residue(stack, "کاو کاوِ سخت جانی ہائے تنہائی نہ پوچھ", "پوچھ").weights == (w("=-"),)


def test_the_extra_short_is_not_put_on_a_word_that_has_none(stack: ScansionStack) -> None:
    assert residue(stack, "کاو کاوِ سخت جانی ہائے تنہائی نہ کر", "کر").weights == (w("="),)


# --- many lines together


@pytest.mark.parametrize(
    ("lines", "tier", "first"),
    [
        (["=x"] * 3, Tier.HIGH, "=x"),
        (["=x", "=x", "=x", "=x -=x"], Tier.HIGH, "=x"),  # one leaves it open
        (["=x"] * 2, Tier.MEDIUM, "=x"),
        (["=- =", "=- -="], Tier.MEDIUM, "=-"),  # only one fits both
        (["=- ="] * 5, Tier.LOW, "="),  # never told apart, however often seen
        (["=x", "=x", "=x", "-=x"], Tier.CONFLICT, "=x"),
        (["=x"] * 3 + ["-=x"] * 3, Tier.VARIES, "=x"),
        (["=x"] * 20 + ["-=x"], Tier.HIGH, "=x"),  # a misprint
        (["=x"] * 18 + ["-=x"], Tier.CONFLICT, "=x"),
        (["=x"] * 3 + [""] * 3, Tier.MEDIUM, "=x"),  # as many lines do not fit at all
    ],
)
def test_how_sure_a_weight_is(lines: list[str], tier: Tier, first: str) -> None:
    found = judge("لفظ", seen(*lines))
    assert found is not None
    assert (found.tier, found.weights[0]) == (tier, w(first))


def test_the_lines_that_gainsay_a_sure_weight_are_named() -> None:
    found = judge("لفظ", seen(*["=x"] * 20, "-=x"))
    assert found is not None
    assert [s.text for s in found.exceptions] == ["-=x"]


def test_a_stray_line_says_nothing_of_the_spelling() -> None:
    stray = seen("-=x", poem="q", is_spelled=False)
    found = judge("لفظ", [*seen(*["=x"] * 20), *stray])
    assert found is not None
    row = infer_weights.as_row(found, [w("=x")])
    assert (row["tier"], row["spelling_agrees"]) == ("high", True)


def test_a_weight_against_the_spelling_is_never_sure() -> None:
    found = judge("لفظ", seen(*["=x"] * 9, is_spelled=False))
    assert found is not None and found.tier is Tier.MEDIUM


def test_a_line_in_two_editions_counts_once() -> None:
    once = Sighting("a", "ایک", "ایک", Residue((w("=x"),)))
    found = judge("لفظ", [once, replace(once, poem="b"), replace(once, poem="c")])
    assert found is not None
    assert (found.tier, len(found.sightings), found.poems) == (Tier.MEDIUM, 1, 1)


def test_a_word_no_line_says_anything_of() -> None:
    assert judge("لفظ", seen("", "")) is None


# --- poems, round after round


def test_a_poem_locks_its_meter_by_the_lines_it_is_sure_of(stack: ScansionStack) -> None:
    found = Expander(stack).read([Poem("p", (CLEAN, *SURE))], {})
    assert (found.locked, dict(found.by_unknown)) == (1, {0: 4, 1: 1})
    assert found.candidates["زرغامی"].weights == (w("==x"),)


def test_a_poem_of_many_meters_locks_none(stack: ScansionStack) -> None:
    other = (
        "ہزاروں خواہشیں ایسی کہ ہر خواہش پہ دم نکلے",
        "بازیچۂ اطفال ہے دنیا مرے آگے",
        "دل ہی تو ہے نہ سنگ و خشت درد سے بھر نہ آئے کیوں",
    )
    found = Expander(stack).read([Poem("p", (CLEAN, *SURE[:2], *other))], {})
    assert found.locked == 0 and not found.candidates
    assert found.plights["زرغامی"].reason(None) == "meter not sure"


def test_what_one_round_finds_opens_lines_for_the_next(stack: ScansionStack) -> None:
    """Three lines tell زرغامی; the fourth has خرغام too, which waits for it."""
    lines = (
        CLEAN,
        CLEAN.replace("تحریر", "تصویر"),
        CLEAN.replace("کس", "جس"),
        "نقش زرغامی ہے کس خرغام کی تحریر کا",
    )
    first, second, *_ = Expander(stack).rounds([Poem("p", (*lines, *SURE))])
    assert first.high == {"زرغامی": w("==x")}
    assert "خرغام" not in first.candidates
    assert first.plights["خرغام"].others == 1
    assert second.staged == {"زرغامی": w("==x")}
    assert second.candidates["خرغام"].weights == (w("==-"),)
    assert second.by_unknown[2] == 0 < first.by_unknown[2]


def test_the_rounds_end_when_nothing_is_new(stack: ScansionStack) -> None:
    rounds = list(Expander(stack).rounds([Poem("p", (CLEAN, *SURE))]))
    assert len(rounds) == 1


def test_a_known_word_can_be_hidden(stack: ScansionStack) -> None:
    text = "نقش فریادی ہے کس کی شوخیِ تحریر کا"
    found = Expander(stack).read([Poem("p", (text, *SURE))], {}, {"پیرہن"})
    assert found.candidates["پیرہن"].weights == (w("=-="),)


# --- files


def test_the_lines_of_a_jsonl_file(tmp_path: Path) -> None:
    rows = [{"poem_id": p, "text": t} for p, t in [("a", "ایک"), ("a", "دو"), ("b", "تین")]]
    path = tmp_path / "dagh.jsonl"
    path.write_text("\n".join(json.dumps(row) for row in rows), encoding="utf-8")
    assert list(poems_in(path)) == [Poem("dagh|a", ("ایک", "دو")), Poem("dagh|b", ("تین",))]


def test_the_lines_of_a_tei_file(tmp_path: Path) -> None:
    path = tmp_path / "dagh.xml"
    path.write_text(
        """<TEI xmlns="http://www.tei-c.org/ns/1.0"><text><body><div xml:id="diwan">
        <div type="ghazal" xml:id="g1"><lg><l>دلِ <seg>ناداں</seg><note>حاشیہ</note> تجھے</l>
        <l><app><lem>آخر</lem><rdg>آخِر</rdg></app> اس</l></lg><note><l>نثر</l></note></div>
        <div type="ghazal" xml:id="g2"><lg><l>ہم</l></lg></div></div></body></text></TEI>""",
        encoding="utf-8",
    )
    assert list(poems_in(path)) == [
        Poem("dagh|g1", ("دلِ ناداں تجھے", "آخر اس")),
        Poem("dagh|g2", ("ہم",)),
    ]


def test_another_kind_of_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "page.xml"
    path.write_text("<html/>", encoding="utf-8")
    with pytest.raises(ValueError, match="neither JSONL nor TEI"):
        list(poems_in(path))


def test_what_is_written_for_review(
    stack: ScansionStack, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    corpus = tmp_path / "poems.jsonl"
    lines = (CLEAN, CLEAN.replace("کس", "جس"), CLEAN.replace("تحریر", "تصویر"), *SURE)
    rows = [json.dumps({"poem_id": "p", "text": t}, ensure_ascii=False) for t in lines]
    corpus.write_text("\n".join(rows), encoding="utf-8")
    ledger = tmp_path / "corrections.yaml"
    ledger.write_text("# head\ncorrections: []\n", encoding="utf-8")
    monkeypatch.setattr(infer_weights, "LEDGER", ledger)
    monkeypatch.setattr(infer_weights, "build_stack", lambda _: stack)
    monkeypatch.setattr("sys.argv", ["x", str(corpus), "--out", str(tmp_path / "o"), "--write"])
    infer_weights.main()
    (row,) = map(json.loads, (tmp_path / "o" / "inferred_candidates.jsonl").open(encoding="utf-8"))
    assert (row["word"], row["weights"], row["tier"], row["count"]) == (
        "زرغامی",
        ["==x"],
        "high",
        3,
    )
    assert row["samples"][0]["poem"] == "poems|p"
    assert "| 1 | 0 | 1 | 1 | 3 | 3 | 0 |" in (tmp_path / "o" / "summary.md").read_text("utf-8")
    assert ("زرغامی" in ledger.read_text("utf-8")) is not row["engine_agrees"]
