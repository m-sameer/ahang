"""The Arabic article: ال joined to the word before it, in one token or in two."""

from __future__ import annotations

from pathlib import Path

import pytest

from aruuz.core import LicenseKind, ReadingSource, ScoringConfig, WordReading
from aruuz.scansion.compose import ScansionStack, build_stack
from aruuz.scansion.licenses import LicenseRules, Option, load_license_rules, word_options
from aruuz.scansion.normalizer import UrduNormalizer
from aruuz.scansion.scanner import UrduWordScanner

DATA = Path(__file__).resolve().parents[2] / "data"
CONFIG = ScoringConfig()
AL = LicenseKind.AL_PREFIX_ABSORPTION


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(DATA)


@pytest.fixture(scope="module")
def rules() -> LicenseRules:
    return load_license_rules(DATA)


def read(stack: ScansionStack, rules: LicenseRules, text: str) -> tuple[WordReading, ...]:
    scanner = UrduWordScanner(rules[AL].article)
    return scanner.read(UrduNormalizer().normalize(text), stack.lexicon)


def options(
    stack: ScansionStack, rules: LicenseRules, text: str
) -> tuple[tuple[Option, ...], ...]:
    line = UrduNormalizer().normalize(text)
    return word_options(line, read(stack, rules, text), rules)


def joined(stack: ScansionStack, rules: LicenseRules, text: str) -> set[tuple[int, ...]]:
    """Weights of a two-word phrase over its joined path only."""
    first, second = options(stack, rules, text)
    return {
        a.weights + b.weights for a in first if a.joins_next for b in second if b.is_joined
    }


@pytest.mark.parametrize(
    ("word", "weights"),
    [
        # 1. a one-letter preposition
        ("بالفرض", (2, 2, 1)),
        ("بالضرور", (2, 1, 2, 1)),
        ("والشمس", (2, 2, 1)),
        ("واللہ", (2, 2)),
        ("کالاول", (2, 2, 2)),
        # 2. an open long vowel
        ("ذوالجلال", (2, 1, 2, 1)),
        ("ابوالفضل", (1, 2, 2, 1)),
        ("فی\u200cالحال", (2, 2, 1)),
        # 3. a final consonant of its own
        ("دارالسلام", (2, 2, 1, 2, 1)),
        ("دارالاسلام", (2, 2, 2, 2, 1)),
        ("عبداللہ", (2, 2, 2)),
        ("بیت\u200cالمال", (2, 2, 2, 1)),
    ],
)
def test_one_token(
    stack: ScansionStack, rules: LicenseRules, word: str, weights: tuple[int, ...]
) -> None:
    (reading,) = read(stack, rules, word)
    assert reading.weights == weights


def test_the_second_reading_of_allah_ends_in_its_he(
    stack: ScansionStack, rules: LicenseRules
) -> None:
    for word, weights in (("واللہ", (2, 2, 1)), ("عبداللہ", (2, 2, 2, 1))):
        assert weights in read(stack, rules, word)[0].alternatives


@pytest.mark.parametrize(
    ("phrase", "weights"),
    [
        ("فی الحال", (2, 2, 1)),
        ("علیٰ الصباح", (1, 2, 1, 2, 1)),
        ("روح الامیں", (2, 2, 1, 2)),
        ("غریب الدیار", (1, 2, 2, 1, 2, 1)),
        ("بیت الصنم", (2, 2, 1, 2)),
        ("بیت المقدس", (2, 2, 1, 2, 2)),
        ("بسم اللہ", (2, 2, 2)),
        ("ملک الموت", (1, 1, 2, 2, 1)),
        ("صاحب البیت", (2, 1, 2, 2, 1)),
        ("مجمع البحرین", (2, 1, 2, 2, 2, 1)),
        ("رحمت اللہ", (2, 1, 2, 2)),
        ("رب العالمین", (2, 2, 2, 1, 2, 1)),  # رَبّ
        ("حق الیقین", (2, 2, 1, 2, 1)),  # حَقّ
        ("کعبۃ اللہ", (2, 1, 2, 2)),
        ("کعبۃ اللہ", (2, 1, 2, 2, 1)),
        ("رحمۃ اللہ", (2, 1, 2, 2)),
        ("لیلۃ القدر", (2, 1, 2, 2, 1)),
        ("حیاۃ الموت", (1, 2, 2, 2, 1)),
    ],
)
def test_two_tokens(
    stack: ScansionStack, rules: LicenseRules, phrase: str, weights: tuple[int, ...]
) -> None:
    assert weights in joined(stack, rules, phrase)


def test_a_doubled_final_does_not_split(stack: ScansionStack, rules: LicenseRules) -> None:
    assert joined(stack, rules, "حق الیقین") == {(2, 2, 1, 2, 1)}


@pytest.mark.parametrize(
    "word", ["خیال", "والد", "بالغ", "کالا", "فالتو", "عالم", "مخالفت", "نالہ", "لالہ"]
)
def test_dictionary_words_are_not_cut(
    stack: ScansionStack, rules: LicenseRules, word: str
) -> None:
    (reading,) = read(stack, rules, word)
    entry = stack.lexicon.lookup(word)
    assert entry is not None
    assert reading.source is ReadingSource.LEXICON
    assert (reading.weights, *reading.alternatives) == entry.readings


@pytest.mark.parametrize("word", ["والوں", "بالیدن", "ڈالتی", "نہالوں", "مالدار", "سالخورد"])
def test_unknown_words_with_al_inside_are_not_cut_there(
    stack: ScansionStack, rules: LicenseRules, word: str
) -> None:
    article = rules[AL].article
    assert article is not None
    assert article.one_token(word, stack.lexicon) == ()


@pytest.mark.parametrize(
    "word",
    [
        "الفاظ", "الزام", "الفت", "الہام", "التجا", "الماس", "الگ", "الٹا", "البتہ", "الو",
        "الجھا", "الحاد", "الہی", "التماس",
    ],
)
def test_words_that_only_begin_like_the_article(
    stack: ScansionStack, rules: LicenseRules, word: str
) -> None:
    for before in ("روح", "فی"):
        assert joined(stack, rules, f"{before} {word}") == set()


def test_both_paths_stay_open_and_never_mix(stack: ScansionStack, rules: LicenseRules) -> None:
    first, second = options(stack, rules, "روح الامیں")
    assert {(o.weights, o.joins_next) for o in first} >= {((2, 1), False), ((2, 2), True)}
    assert {(o.weights, o.is_joined) for o in second} >= {((2, 1, 2), False), ((1, 2), True)}
    # Every full path of the matcher pairs like with like.
    for text in ("روح الامیں", "غریب الدیار"):
        a, b = options(stack, rules, text)
        coupled = {x.weights + y.weights for x in a for y in b if x.joins_next == y.is_joined}
        mixed = {x.weights + y.weights for x in a for y in b} - coupled
        assert mixed
        result = stack.engine.scan(text, CONFIG)
        for candidate in result.candidates:
            assert len(candidate.word_weights) == 2




@pytest.mark.parametrize(
    ("raw", "slug", "phrases"),
    [
        ("تو کر لیتا ہے یہ بال و پرِ روح الامیں پیدا", "hazaj_musamman_salim", 1),
        ("قصور وار، غریب الدیار ہوں لیکن", "mujtathth_musamman_makhbun_mahzuf", 1),
        ("وہ ہے بیت الصنم میں بھی تو ہے بیت المقدس میں", "hazaj_musamman_salim", 2),
    ],
)
def test_classical_lines(stack: ScansionStack, raw: str, slug: str, phrases: int) -> None:
    best = stack.engine.scan(raw, CONFIG).dominant
    assert best is not None
    assert best.meter.slug == slug
    used = [u for u in best.licenses if u.kind is AL]
    assert [raw[u.span.start : u.span.end] for u in used] == ["ال"] * phrases


def test_the_joined_reading_wins_a_tie(stack: ScansionStack) -> None:
    # rab-ban-nās weighs the same with and without joining
    result = stack.engine.scan("کیا رب الناس نے کہا ہے", CONFIG)
    assert any(u.kind is AL for c in result.candidates for u in c.licenses)


def test_the_nearest_meters_keep_the_words_together(stack: ScansionStack) -> None:
    result = stack.engine.scan("تو کر لیتا ہے یہ بال و پرِ روح الامیں", CONFIG)
    for candidate in result.candidates:
        assert len(candidate.word_weights) == len(result.line.words)


def test_an_article_after_an_urdu_word_stays_apart(
    stack: ScansionStack, rules: LicenseRules
) -> None:
    for before in ("میں", "اب", "اس", "ہے"):
        assert joined(stack, rules, f"{before} اللہ") == set()


def test_a_stem_with_two_readings_offers_both(
    stack: ScansionStack, rules: LicenseRules
) -> None:
    # al-mulk and al-malik
    assert joined(stack, rules, "نصرت الملک") == {(2, 1, 2, 2, 1), (2, 1, 2, 1, 2)}


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("معاذ اللہ", {(1, 2, 2, 2), (1, 2, 2, 2, 1)}),
        ("معاذ اللّٰہ", {(1, 2, 2, 2), (1, 2, 2, 2, 1)}),
        ("باذن اللہ", {(1, 2, 2, 2), (1, 2, 2, 2, 1)}),
        ("بِاذنِ اﷲ", {(1, 2, 2, 2), (1, 2, 2, 2, 1)}),
        ("فتح الباب", {(2, 2, 2, 1)}),
        ("فلک الافلاک", {(1, 1, 2, 2, 2, 1)}),
        ("قاضی الحاجات", {(2, 2, 2, 2, 1)}),
    ],
)
def test_adjudicated_phrases(
    stack: ScansionStack, rules: LicenseRules, text: str, expected: set[tuple[int, ...]]
) -> None:
    assert joined(stack, rules, text) == expected


@pytest.mark.parametrize(
    ("raw", "slug"),
    [
        ("نباتاتِ زمیں سے ان کو کیا نسبت؟ معاذ اللہ", "hazaj_musamman_salim"),
        ("نباتاتِ زمیں سے ان کو کیا نسبت؟ معاذ اللّٰہ", "hazaj_musamman_salim"),
        ("اک غزل تم اور پڑھ لو والسلام", "ramal_musaddas_mahzuf"),
        ("اب شکستِ توبہ مے خواروں کو فتح الباب ہے", "ramal_musamman_mahzuf"),
        ("ہے جذبِ مسلمانی سِرِّ فلک الافلاک", "hazaj_musamman_akhrab_salim"),
        ("تری رگوں میں وہی خُوں ہے، قُم بِاذنِ اﷲ", "mujtathth_musamman_makhbun_mahzuf"),
        ("’قُم بِاذنِ اﷲ‘ کہہ سکتے تھے جو، رُخصت ہوئے", "ramal_musamman_mahzuf"),
    ],
)
def test_adjudicated_lines(stack: ScansionStack, raw: str, slug: str) -> None:
    best = stack.engine.scan(raw, CONFIG).dominant
    assert best is not None
    assert best.meter.slug == slug


@pytest.mark.parametrize(
    "raw",
    [
        "نباتاتِ زمیں سے کیا ان کو نسبت؟ معاذ اللّٰہ",
        "اک غزل اور پڑھ لو، والسّلام!",
    ],
)
def test_a_corrupt_line_is_not_forced_into_a_meter(stack: ScansionStack, raw: str) -> None:
    assert stack.engine.scan(raw, CONFIG).dominant is None
