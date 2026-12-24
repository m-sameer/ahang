"""The qafiya engine on well-known matlas and on the manuals' own examples."""

from __future__ import annotations

from pathlib import Path

import pytest

from aruuz.core import KafiyaKind, KafiyaMatcher, KafiyaResult, QafiyaFaultKind, QafiyaNoteKind
from aruuz.rhyme.compose import build_rhyme
from aruuz.rhyme.engine import UrduQafiyaEngine
from aruuz.rhyme.scheme import Form
from aruuz.scansion.lexicon import SqliteLexicon
from aruuz.scansion.normalizer import UrduNormalizer

DATA = Path(__file__).resolve().parents[2] / "data"


@pytest.fixture(scope="module")
def engine() -> UrduQafiyaEngine:
    return build_rhyme(DATA, SqliteLexicon(DATA / "aruuz_nigar.db"))


def analyze(engine: UrduQafiyaEngine, *lines: str) -> KafiyaResult:
    return engine.analyze([UrduNormalizer().normalize(line) for line in lines])


def faults(result: KafiyaResult) -> list[QafiyaFaultKind]:
    return [f.kind for f in result.faults]


def notes(result: KafiyaResult) -> set[QafiyaNoteKind]:
    return {n.kind for n in result.notes} - {QafiyaNoteKind.VOWEL_UNKNOWN}


def test_implements_the_port(engine: UrduQafiyaEngine) -> None:
    assert isinstance(engine, KafiyaMatcher)


def test_radif_qafiya_and_rawi(engine: UrduQafiyaEngine) -> None:
    lines = (
        "نقش فریادی ہے کس کی شوخیٔ تحریر کا",
        "کاغذی ہے پیرہن ہر پیکرِ تصویر کا",
        "صبح کرنا شام کا لانا ہے جوئے شیر کا",
    )
    result = analyze(engine, *lines)
    assert result.qafiyas == ("تحریر", "تصویر", "شیر")
    assert result.anatomy is not None
    assert (result.anatomy.ridf, result.anatomy.rawi, result.anatomy.radif) == ("ی", "ر", "کا")
    assert result.kind is KafiyaKind.MUQAYYAD
    assert result.is_valid
    for raw, word in zip(lines, result.words, strict=True):
        assert raw[word.span.start : word.span.end] == word.surface
        assert word.radif_span is not None
        assert raw[word.radif_span.start : word.radif_span.end] == "کا"


def test_an_ending_after_the_rawi_is_not_the_rawi(engine: UrduQafiyaEngine) -> None:
    result = analyze(engine, "وہ یہاں آتا ہے", "کوئی جاتا ہے", "دل بھر جاتا ہے", "غم کھاتا ہے")
    assert result.anatomy is not None
    a = result.anatomy
    assert (a.rawi, a.vasl, a.khuruj, a.radif) == ("ا", "ت", "ا", "ہے")


def test_a_rawi_with_a_vowel_is_mutlaq(engine: UrduQafiyaEngine) -> None:
    result = analyze(engine, "وہ دیکھے", "ہم سیکھے")
    assert result.kind is KafiyaKind.MUTLAQ


@pytest.mark.parametrize(
    ("first", "second", "kind"),
    [
        ("کتاب", "آپ", QafiyaFaultKind.IKFA),
        ("نار", "نور", QafiyaFaultKind.SINAD),
        ("صبر", "قہر", QafiyaFaultKind.SINAD),
        ("گوشت", "پوست", QafiyaFaultKind.SINAD),
        ("جَست", "جُست", QafiyaFaultKind.SINAD),  # the vowel before the qaid (hazw)
        ("قَلَمِ", "اَلَمُ", QafiyaFaultKind.IQWA),  # the vowel on the rawi (majra)
        ("کرِیں", "مرَیں", QafiyaFaultKind.IQWA),
        ("حاجتمند", "دردمند", QafiyaFaultKind.ITA),
        ("یاراں", "رنداں", QafiyaFaultKind.SHAYGAN),
        ("مردان", "زنان", QafiyaFaultKind.SHAYGAN),
        ("مرداں", "زناں", QafiyaFaultKind.SHAYGAN),
        ("گمان", "نہاں", QafiyaFaultKind.IKFA),  # a sounded noon is no noon ghunna
        ("زمین", "نہیں", QafiyaFaultKind.IKFA),
    ],
)
def test_faults_of_the_manuals(
    engine: UrduQafiyaEngine, first: str, second: str, kind: QafiyaFaultKind
) -> None:
    result = analyze(engine, f"یہ {first} ہے", f"وہ {second} ہے")
    assert faults(result) == [kind]
    assert not result.is_valid


@pytest.mark.parametrize(
    "words",
    [("دِل", "گُل"), ("پر", "کافر"), ("رب", "صاحب"), ("سر", "پھِر")],
)
def test_another_vowel_before_a_sakin_rawi_is_only_remarked(
    engine: UrduQafiyaEngine, words: tuple[str, str]
) -> None:
    result = analyze(engine, *(f"یہ {w} ہے" for w in words))
    assert (faults(result), result.is_valid) == ([], True)
    assert result.diagnostics == (f"sinad-e-tawjih: {words[0]} / {words[1]}",)


def test_the_odd_vowel_is_named_not_the_usual_one(engine: UrduQafiyaEngine) -> None:
    result = analyze(engine, "یہ پر ہے", "وہ ساغر ہے", "تو کافر ہے", "اک گوہر ہے")
    assert result.diagnostics == ("sinad-e-tawjih: پر / کافر",)


@pytest.mark.parametrize(
    "words",
    [
        ("دہر", "سر"), ("دہر", "زہر"), ("لہر", "سحر"), ("لہر", "زہر"), ("عطر", "ادھر"),
        ("معدن", "گلشن"), ("تظلم", "خم"), ("غم", "خم"),
        ("گُل", "غل"), ("غزل", "چل"), ("دِل", "جھل"),
    ],
)
def test_every_pronunciation_on_record_may_rhyme(
    engine: UrduQafiyaEngine, words: tuple[str, str]
) -> None:
    result = analyze(engine, *(f"یہ {w} ہے" for w in words))
    assert (faults(result), result.diagnostics) == ([], ())


def test_the_dakhil_may_vary(engine: UrduQafiyaEngine) -> None:
    result = analyze(engine, "یہ علامت ہے", "وہ حکایت ہے", "اک سخاوت ہے")
    assert (faults(result), result.is_valid) == ([], True)
    assert result.anatomy is not None
    a = result.anatomy
    assert (a.tasis, a.dakhil, a.rawi) == ("ا", "", "ت")
    assert [w.anatomy.dakhil for w in result.words] == ["م", "ی", "و"]


def test_a_rawi_that_carries_an_izafat_once_is_ghulu(engine: UrduQafiyaEngine) -> None:
    result = analyze(engine, "یہ نظر", "وہ جگر", "اس کا اثرِ")
    assert faults(result) == [QafiyaFaultKind.GHULU]


@pytest.mark.parametrize(
    "words",
    [
        ("دور", "نور"), ("دل", "مشکل"), ("نظر", "جگر"), ("درد", "سرد"), ("دیوانہ", "پروانہ"),
        ("مدعا", "لیلیٰ"), ("خواہ", "اللہ"), ("گو", "وہ"), ("بیمارانہ", "نہ"), ("لگاؤ", "اٹھاؤ"),
        ("ناموس", "طاؤس"), ("آساں", "انساں"), ("نشاں", "گماں"),
        ("اثر", "گُہر"), ("قدم", "اِرم"), ("سپاہی", "الٰہی"), ("حوصلۂ", "سلسلۂ"),
        ("ولایت", "حمایت"), ("گرہ", "زرہ"), ("زور", "اور"),
        ("میدان", "زندان"), ("بہاراں", "گساراں"), ("ارکان", "انسان"), ("مردان", "میدان"),
    ],
)
def test_true_rhymes_have_no_fault(engine: UrduQafiyaEngine, words: tuple[str, str]) -> None:
    result = analyze(engine, *(f"یہ {w} ہے" for w in words))
    assert (faults(result), result.is_valid) == ([], True)


def test_an_unwritten_izafat_is_no_fault(engine: UrduQafiyaEngine) -> None:
    assert faults(analyze(engine, "بازارِ دوست", "رخسارِ دوست", "دیدار دوست")) == []


def test_the_radif_keeps_its_izafat(engine: UrduQafiyaEngine) -> None:
    anatomy = analyze(engine, "کشا موجِ شراب", "ہوا موجِ شراب").anatomy
    assert anatomy is not None
    assert anatomy.radif == "موجِ شراب"


def test_letters_of_one_sound_rhyme_with_a_note(engine: UrduQafiyaEngine) -> None:
    result = analyze(engine, "وہ پاس ہے", "یہ خاص ہے")
    assert result.is_valid
    assert notes(result) == {QafiyaNoteKind.SAME_SOUND}


def test_the_radif_may_be_part_of_the_qafiya_word(engine: UrduQafiyaEngine) -> None:
    last = "میر سے بھلا کھسکا"
    result = analyze(engine, "جس تس کا", "آئنہ کس کا", "چراغ مفلس کا", last)
    assert result.qafiyas[-1] == "کھس"
    assert QafiyaNoteKind.MAMULA in notes(result)
    word = result.words[-1]
    assert last[word.span.start : word.span.end] == "کھس"
    assert word.radif_span is not None
    assert last[word.radif_span.start : word.radif_span.end] == "کا"


def test_a_line_without_the_radif_is_noted(engine: UrduQafiyaEngine) -> None:
    result = analyze(engine, "نظر سے", "جگر سے", "اثر سے", "سفر میں")
    assert not result.is_valid
    assert result.qafiyas == ("نظر", "جگر", "اثر", "")
    assert [n.line for n in result.notes if n.kind is QafiyaNoteKind.RADIF_MISSING] == [3]


def test_a_repeated_qafiya_is_noted(engine: UrduQafiyaEngine) -> None:
    result = analyze(engine, "نظر سے", "جگر سے", "نظر سے")
    assert notes(result) == {QafiyaNoteKind.REPEATED}


def test_a_repeated_matla_word_is_not_taken_for_radif(engine: UrduQafiyaEngine) -> None:
    result = analyze(engine, "بہ جا کریے", "میں جا کریے", "حق ادا کریے")
    assert (result.qafiyas, result.is_valid) == (("جا", "جا", "ادا"), True)


def test_lines_that_do_not_rhyme_have_no_qafiya(engine: UrduQafiyaEngine) -> None:
    result = analyze(engine, "یہ کتاب", "وہ قلم", "اک چراغ")
    assert (result.kind, result.anatomy, result.is_valid) == (None, None, False)


@pytest.mark.parametrize("lines", [(), ("ایک ہی مصرع",), ("", "")])
def test_too_little_text_is_no_error(engine: UrduQafiyaEngine, lines: tuple[str, ...]) -> None:
    assert not analyze(engine, *lines).is_valid


# --- which lines rhyme ---------------------------------------------------------

GHAZAL = ("اک نظر سے", "یہ جگر سے", "کوئی بات", "ہر اثر سے", "وہ شام", "اس سفر سے")


def rhyming(engine: UrduQafiyaEngine, lines: tuple[str, ...], form: Form) -> list[tuple[int, ...]]:
    normalized = [UrduNormalizer().normalize(line) for line in lines]
    return [group.lines for group in engine.analyze_poem(normalized, form)]


def test_a_ghazal_rhymes_in_its_matla_and_every_second_line(engine: UrduQafiyaEngine) -> None:
    assert rhyming(engine, GHAZAL, Form.GHAZAL) == [(0, 1, 3, 5)]


def test_a_first_line_with_another_vowel_is_no_matla(engine: UrduQafiyaEngine) -> None:
    # without a radif, one shared last letter may be chance
    lines = ("یہ گُل", "وہ محفل", "کوئی بات", "اک منزل", "وہ شام", "یہ مشکل")
    assert rhyming(engine, lines, Form.GHAZAL) == [(1, 3, 5)]


def test_a_ghazal_without_a_matla(engine: UrduQafiyaEngine) -> None:
    lines = ("کوئی بات", *GHAZAL[1:])
    assert rhyming(engine, lines, Form.GHAZAL) == [(1, 3, 5)]


def test_masnavi_and_rubai(engine: UrduQafiyaEngine) -> None:
    assert rhyming(engine, GHAZAL, Form.MASNAVI) == [(0, 1), (2, 3), (4, 5)]
    assert rhyming(engine, GHAZAL[:4], Form.RUBAI) == [(0, 1, 3)]
