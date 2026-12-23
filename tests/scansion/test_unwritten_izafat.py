"""An izafat the printer left out: accepted only where it brings a line
into the meter of its poem."""

from __future__ import annotations

from pathlib import Path

import pytest

from aruuz.core import LicenseKind, ScoringConfig
from aruuz.scansion.compose import ScansionStack, build_stack

DATA = Path(__file__).resolve().parents[2] / "data"
CONFIG = ScoringConfig()


@pytest.fixture(scope="module")
def stack() -> ScansionStack:
    return build_stack(DATA)


TOBA = "اب شکست توبہ مے خواروں کو فتح الباب ہے"
IN_ITS_METER = "نقش فریادی ہے کس کی شوخیٔ تحریر کا"


def test_a_line_comes_into_the_meter_of_its_poem(stack: ScansionStack) -> None:
    results = stack.engine.scan_lines([IN_ITS_METER, TOBA], CONFIG)
    best = results[1].dominant
    assert best is not None
    assert best.meter.slug == "ramal_musamman_mahzuf"
    (used,) = [u for u in best.licenses if u.kind is LicenseKind.IZAFAT]
    assert used.word_index == 1
    assert TOBA[used.span.start : used.span.end] == "ت"


def test_a_line_alone_is_not_guessed_at(stack: ScansionStack) -> None:
    assert stack.engine.scan(TOBA, CONFIG).dominant is None


def test_a_line_that_fits_as_written_is_left_alone(stack: ScansionStack) -> None:
    raw = "ہزاروں خواہشیں ایسی کہ ہر خواہش پہ دم نکلے"
    for result in stack.engine.scan_lines([raw, raw], CONFIG):
        assert result == stack.engine.scan(raw, CONFIG)


def test_a_corrupt_line_stays_without_a_meter(stack: ScansionStack) -> None:
    restored = "نباتاتِ زمیں سے ان کو کیا نسبت؟ معاذ اللہ"
    corrupt = "نباتاتِ زمیں سے کیا ان کو نسبت؟ معاذ اللّٰہ"
    assert stack.engine.scan_lines([restored, corrupt], CONFIG)[1].dominant is None


def test_a_meter_that_fits_almost_anything_does_not_count(stack: ScansionStack) -> None:
    hindi = "پتا پتا بوٹا بوٹا حال ہمارا جانے ہے"
    line = "اب کہتے ہیں خلط کیسا جان نہیں پہچان نہیں"
    first, second = stack.engine.scan_lines([hindi, line], CONFIG)
    assert first.dominant is not None
    assert first.dominant.meter.slug == "hindi_mutaqarib_musamman_mudaaf"
    assert second.dominant is None
