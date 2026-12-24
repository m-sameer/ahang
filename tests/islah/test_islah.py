"""Islah: small repairs that bring a line back to its meter."""

from __future__ import annotations

from pathlib import Path

import pytest

from aruuz.core import DivergenceKind, ScoringConfig
from aruuz.islah.compose import build_islah
from aruuz.islah.engine import IslahEngine, LineReview, RepairKind, Review
from aruuz.islah.repairs import with_izafat
from aruuz.scansion.compose import build_stack
from aruuz.scansion.meter_data import MeterDataError

DATA = Path(__file__).resolve().parents[2] / "data"
CONFIG = ScoringConfig()
AAH = "آہ کو چاہیے اک عمر اثر ہونے تک"
KAUN = "کون جیتا ہے تری زلف کے سر ہونے تک"
DAM = "دامِ ہر موج میں ہے حلقۂ صد کامِ نہنگ"
HINDI = "الٹی ہو گئیں سب تدبیریں کچھ نہ دوا نے کام کیا"


def _build(folder: Path) -> IslahEngine:
    return build_islah(folder, build_stack(DATA))


@pytest.fixture(scope="module")
def engine(tmp_path_factory: pytest.TempPathFactory) -> IslahEngine:
    """With every pair approved, whatever the shipped file says."""
    folder = tmp_path_factory.mktemp("data")
    text = (DATA / "islah.yaml").read_text(encoding="utf-8")
    (folder / "islah.yaml").write_text(
        text.replace("status: proposed", "status: approved"), encoding="utf-8"
    )
    return _build(folder)


def third(review: Review) -> LineReview:
    return review.lines[2]


def repairs(engine: IslahEngine, line: str) -> list[tuple[RepairKind, str]]:
    """Suggestions for ``line`` in the ghazal of آہ کو چاہیے."""
    return [(s.kind, s.text) for s in third(engine.review([AAH, KAUN, line], CONFIG)).suggestions]


def test_a_line_in_the_meter_is_left_alone(engine: IslahEngine) -> None:
    review = engine.review([AAH, KAUN, DAM], CONFIG)
    assert review.meter is not None
    assert all(line.fits and not line.suggestions for line in review.lines)


def test_the_other_form_of_a_word(engine: IslahEngine) -> None:
    broken = AAH.replace("اک", "ایک")
    assert repairs(engine, broken)[0] == (RepairKind.FORM, AAH)


def test_a_small_word_too_many(engine: IslahEngine) -> None:
    broken = AAH.replace("اک عمر", "اب اک عمر")
    assert (RepairKind.DROP, AAH) in repairs(engine, broken)


def test_an_izafat_too_few_or_too_many(engine: IslahEngine) -> None:
    heart, pain = "دلِ ناداں تجھے ہوا کیا ہے", "آخر اس درد کی دوا کیا ہے"
    found = third(engine.review([heart, pain, heart.replace("دلِ", "دل")], CONFIG))
    assert (RepairKind.IZAFAT, heart) in [(s.kind, s.text) for s in found.suggestions]
    assert (RepairKind.IZAFAT, KAUN) in repairs(engine, KAUN.replace("سر", "سرِ"))


def test_a_line_that_needs_an_unwritten_izafat_stands_but_is_told(engine: IslahEngine) -> None:
    naqsh, kaghaz = "نقش فریادی ہے کس کی شوخیِ تحریر کا", "کاغذی ہے پیرہن ہر پیکرِ تصویر کا"
    found = third(engine.review([naqsh, kaghaz, kaghaz.replace("پیکرِ", "پیکر")], CONFIG))
    assert found.fits
    assert found.unwritten == (4,)
    assert [(s.kind, s.text) for s in found.suggestions] == [(RepairKind.IZAFAT, kaghaz)]


def test_the_sign_of_an_izafat_suits_the_last_letter() -> None:
    signs = {"دل": "دلِ", "نغمہ": "نغمۂ", "راہ": "راہِ", "مہ": "مہِ", "دعا": "دعائے", "شوخی": "شوخیِ"}
    assert {word: with_izafat(word) for word in signs} == signs


def test_an_izafat_joins_only_persian_and_arabic_words(engine: IslahEngine) -> None:
    for kind, text in repairs(engine, "کون جیتا ہے گھر آنگن کے سر ہونے تک"):
        assert kind is not RepairKind.IZAFAT, text


def test_the_last_word_carries_the_rhyme_and_stays(engine: IslahEngine) -> None:
    for line in ("ہونے تک کون جیتا ہے تری زلف کے سر", "آہ کو چاہیے عمر اک اثر ہونے تک"):
        assert all(text.endswith(line.split()[-1]) for _, text in repairs(engine, line))


def test_every_suggestion_scans_and_says_what_changed(engine: IslahEngine) -> None:
    review = engine.review([AAH, KAUN, AAH.replace("اک", "ایک")], CONFIG)
    line = third(review)
    assert not line.fits
    assert line.suggestions
    assert len(line.suggestions) <= 5
    for s in line.suggestions:
        assert s.result.dominant is not None
        assert s.result.dominant.meter == review.meter
        assert s.result.line.raw == s.text
    first = next(iter(line.suggestions))
    assert (first.before, first.after) == ("ایک", "اک")


def test_the_break_is_shown_against_the_poems_own_meter(engine: IslahEngine) -> None:
    review = engine.review([AAH, KAUN, "کون جیتا ہے تری زلف کے سر"], CONFIG)
    nearest = third(review).result.candidates[0]
    assert nearest.meter == review.meter
    assert {d.kind for d in nearest.divergences} == {DivergenceKind.MISSING_SYLLABLE}


def test_the_poet_may_name_the_meter(engine: IslahEngine) -> None:
    slug = engine.review([AAH, KAUN], CONFIG)
    assert slug.meter is not None
    broken = AAH.replace("اک", "ایک")
    review = engine.review([broken], CONFIG, slug.meter.slug)
    assert review.meter == slug.meter
    assert review.lines[0].suggestions[0].text == AAH
    with pytest.raises(KeyError):
        engine.review([AAH], CONFIG, "no-such-meter")


def test_free_count_meters_get_no_suggestions(engine: IslahEngine) -> None:
    review = engine.review([HINDI, HINDI, HINDI + " اب تو ہم نے"], CONFIG)
    assert review.meter is not None
    assert not review.repairable
    assert not any(line.suggestions for line in review.lines)


def test_punctuation_survives_a_repair(engine: IslahEngine) -> None:
    broken = "آہ کو چاہیے، ایک عمر اثر ہونے تک!"
    assert repairs(engine, broken)[0][1] == "آہ کو چاہیے، اک عمر اثر ہونے تک!"


def test_a_very_long_line_is_not_searched(engine: IslahEngine) -> None:
    assert repairs(engine, "اب " * 90 + KAUN) == []


def test_a_pair_that_waits_for_review_does_nothing(tmp_path: Path) -> None:
    text = (DATA / "islah.yaml").read_text(encoding="utf-8")
    (tmp_path / "islah.yaml").write_text(
        text.replace("status: approved", "status: proposed"), encoding="utf-8"
    )
    found = repairs(_build(tmp_path), AAH.replace("اک", "ایک"))
    assert all(kind is not RepairKind.FORM for kind, _ in found)


def test_mistakes_in_the_file_are_named(tmp_path: Path) -> None:
    text = (DATA / "islah.yaml").read_text(encoding="utf-8")
    (tmp_path / "islah.yaml").write_text(
        text.replace("forms: [یہاں, یاں]", "forms: [یہاں]"), encoding="utf-8"
    )
    with pytest.raises(MeterDataError, match=r"islah\.yaml"):
        _build(tmp_path)


def test_a_line_far_from_the_meter_is_not_searched(
    engine: IslahEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(engine, "_suggestions", lambda *_: pytest.fail("searched"))
    far = third(engine.review([AAH, KAUN, f"{KAUN} {KAUN}"], CONFIG))
    assert (far.fits, far.suggestions) == (False, ())


def test_words_are_never_moved(engine: IslahEngine) -> None:
    assert "move" not in {kind.value for kind in RepairKind}
    for _, text in repairs(engine, "تری کون جیتا ہے زلف کے سر ہونے تک"):
        assert text != KAUN


def test_a_line_however_short_or_long_is_held_against_the_meter(engine: IslahEngine) -> None:
    for line in ("کون", f"{KAUN} {KAUN}"):
        found = third(engine.review([AAH, KAUN, line], CONFIG))
        assert not found.fits
        assert found.result.candidates[0].divergences


def test_when_no_line_scans_the_nearest_meter_is_used(engine: IslahEngine) -> None:
    cut = "ہزاروں خواہشیں ایسی کہ ہر خواہش پہ دم"
    review = engine.review([cut], CONFIG)
    known = engine.review([f"{cut} نکلے"], CONFIG)
    assert known.meter is not None
    assert not known.is_nearest
    assert review.is_nearest
    assert review.meter is not None
    assert review.meter.slug == "hazaj_musamman_mahzuf"


def test_repairs_are_looked_for_only_if_asked(
    engine: IslahEngine, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(engine, "_suggestions", lambda *_: pytest.fail("searched"))
    broken = AAH.replace("اک عمر", "اب اک عمر")
    found = third(engine.review([AAH, KAUN, broken], CONFIG, suggest=False))
    assert (found.fits, found.suggestions) == (False, ())


def test_all_before_the_break_is_in_the_meter(engine: IslahEngine) -> None:
    """Of the places that could be blamed, the last: a half-written line lacks its end."""
    found = third(engine.review([AAH, KAUN, "کون جیتا ہے تری زلف کے سر"], CONFIG))
    candidate = found.result.candidates[0]
    own = sum(map(len, candidate.word_weights))
    assert [d.position for d in candidate.divergences] == [own] * 3


def test_a_line_that_does_not_fit_always_shows_where(engine: IslahEngine) -> None:
    """The extra short a misra may end in is a short of its own, not a weakened vowel."""
    line = "قاتل اگر رقیب ہے تو تم گواہ ہو"
    slug = "mudari_musamman_akhrab_makfuf_mahzuf"
    assert engine.review([line], CONFIG, slug).lines[0].fits
    (found,) = engine.review([f"{line} ہو"], CONFIG, slug).lines
    assert not found.fits
    kinds = [d.kind for d in found.result.candidates[0].divergences]
    assert kinds == [DivergenceKind.EXTRA_SYLLABLE]
