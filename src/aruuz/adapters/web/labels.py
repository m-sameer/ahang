"""Every Urdu word the pages say that does not come from ``data/``."""

from __future__ import annotations

from aruuz.core import (
    DivergenceKind,
    KafiyaKind,
    LicenseKind,
    MeterCategory,
    QafiyaFaultKind,
    QafiyaNoteKind,
)

from ..analysis import Agreement
from ..bootstrap import TAWJIH, Form, RepairKind
from ..golden import Outcome

LICENSES = {
    LicenseKind.ISQAT_E_HARF: "اسقاطِ حرف",
    LicenseKind.HE_E_MUKHTAFI: "ہائے مختفی",
    LicenseKind.WAU_E_MA_DULA: "واوِ معدولہ",
    LicenseKind.WAW_E_ATF: "واوِ عطف",
    LicenseKind.IZAFAT: "اضافت",
    LicenseKind.NUN_E_GHUNNA: "نونِ غنہ",
    LicenseKind.AL_PREFIX_ABSORPTION: "الف لام کا ادغام",
    LicenseKind.WORD_GRAFTING: "الفِ وصل",
    LicenseKind.FINAL_VOWEL_WEAKENING: "آخری حرفِ علت کا اسقاط",
    LicenseKind.NASAL_CODA_SPLIT: "نونِ غنہ پر لفظ کی تقسیم",
    LicenseKind.ISHBA: "اشباع",
    LicenseKind.TASHDID: "تشدید",
}

CATEGORIES = {
    MeterCategory.REGULAR: "عام بحریں",
    MeterCategory.RUBAI: "رباعی کے اوزان",
    MeterCategory.HINDI: "بحرِ ہندی",
    MeterCategory.ZAMZAMA: "بحرِ زمزمہ",
}

ERRORS = {
    "empty": "پہلے کوئی مصرع لکھیے۔",
    "no_words": "اس متن میں کوئی اردو لفظ نہیں ملا۔ مصرع اردو رسم الخط میں لکھیے۔",
    "line_too_long": "کوئی سطر تین سو حروف سے لمبی ہے۔ ہر مصرع الگ سطر میں لکھیے۔",
    "too_many_lines": "ایک بار میں زیادہ سے زیادہ پانچ سو مصرعے لکھیے۔",
    "too_many_for_islah": "اصلاح کے لیے ایک بار میں زیادہ سے زیادہ چالیس مصرعے لکھیے۔",
}

AGREEMENT = {
    Agreement.SAME: "دونوں نے ایک ہی بحر بتائی",
    Agreement.DIFFERENT: "دونوں نے الگ بحر بتائی",
    Agreement.ONLY_CURRENT: "صرف نئے انجن کو بحر ملی",
    Agreement.ONLY_LEGACY: "صرف پرانے انجن کو بحر ملی",
    Agreement.NEITHER: "کسی کو بحر نہیں ملی",
}

FORMS = {
    Form.GHAZAL: "غزل، قصیدہ یا قطعہ",
    Form.MASNAVI: "مثنوی",
    Form.RUBAI: "رباعی",
}
KINDS = {KafiyaKind.MUQAYYAD: "مقید", KafiyaKind.MUTLAQ: "مطلق"}
KINDS_EXPLAINED = {
    KafiyaKind.MUQAYYAD: "حرفِ روی ساکن ہے",
    KafiyaKind.MUTLAQ: "حرفِ روی متحرک ہے",
}
LETTERS = {  # in the order they stand in the word
    "tasis": "تاسیس",
    "dakhil": "دخیل",
    "ridf": "ردف",
    "ridf_e_zaid": "ردفِ زائد",
    "qaid": "قید",
    "rawi": "حرفِ روی",
    "vasl": "وصل",
    "khuruj": "خروج",
    "mazid": "مزید",
    "nairah": "نائرہ",
}
FAULTS = {
    QafiyaFaultKind.ITA: ("ایطا", "مطلع کے دونوں قافیے صرف ایک ہی لاحقے سے ملتے ہیں"),
    QafiyaFaultKind.SHAYGAN: ("شایگاں", "مطلع کے دونوں قافیے صرف جمع کی علامت سے ملتے ہیں"),
    QafiyaFaultKind.SINAD: ("سناد", "ردف یا قید کا حرف، یا اس سے پہلے کی حرکت الگ ہے"),
    QafiyaFaultKind.IQWA: ("اقوا", "متحرک حرفِ روی کی اپنی حرکت الگ ہے"),
    QafiyaFaultKind.IKFA: ("اکفا", "حرفِ روی الگ ہے"),
    QafiyaFaultKind.GHULU: ("غلو", "حرفِ روی کہیں ساکن ہے اور کہیں متحرک"),
}
NOTES = {
    QafiyaNoteKind.SAME_SOUND: "ہم آواز حرف، لکھنے میں الگ",
    QafiyaNoteKind.MAMULA: "قافیۂ معمولہ: ردیف لفظ کے اندر ہے",
    QafiyaNoteKind.REPEATED: "قافیہ دہرایا گیا ہے",
    QafiyaNoteKind.RADIF_MISSING: "مصرعے کے آخر میں ردیف نہیں",
    QafiyaNoteKind.VOWEL_UNKNOWN: "روی سے پہلے کی حرکت لغت میں نہیں",
}

# Diagnostics of a valid qafiya, by what they begin with.
ADVICE = {TAWJIH: "سنادِ توجیہ، جو جائز ہے: ساکن روی سے پہلے کی حرکت الگ ہے"}

GOLDEN = "پریچٹ کا مجموعہ"
QAFIYA_SET = "قافیے کا امتحان"
POETS = {"ghalib": "غالب", "mir": "میر"}
OUTCOMES = {
    Outcome.RIGHT: "درست بحر ملی",
    Outcome.WRONG: "کوئی اور بحر ملی",
    Outcome.NONE: "بحر نہیں ملی",
}

NOT_FOUND = "یہ صفحہ موجود نہیں۔"
BAD_REQUEST = "یہ پتا درست نہیں۔"
FAILED = "تقطیع مکمل نہیں ہو سکی۔ دوبارہ کوشش کیجیے۔"

_LONG, _SHORT = "بلند", "کوتاہ"


def weight(value: int) -> str:
    return _LONG if value == 2 else _SHORT


def divergence(kind: DivergenceKind, expected: int, actual: int, word: str | None) -> str:
    place = f"«{word}»" if word else "مصرعے کا آغاز"
    if kind is DivergenceKind.EXTRA_SYLLABLE:
        return f"{place}: ایک ہجا زائد ہے"
    if kind is DivergenceKind.MISSING_SYLLABLE:
        return f"{place}: یہاں ایک {weight(expected)} ہجا کم ہے"
    return f"{place}: {weight(expected)} ہجا چاہیے، {weight(actual)} آیا ہے"


def repair(kind: RepairKind, before: str, after: str) -> str:
    if kind is RepairKind.DROP:
        return f"«{before}» نکال کر"
    if kind is RepairKind.MOVE:
        return f"«{before}» کو «{after}» کے بعد لا کر" if after else f"«{before}» کو شروع میں لا کر"
    if kind is RepairKind.IZAFAT:
        return f"اضافت: «{before}» کی جگہ «{after}»"
    return f"«{before}» کی جگہ «{after}»"


def urdu_digits(number: float | str) -> str:
    return str(number).translate(str.maketrans("0123456789.", "۰۱۲۳۴۵۶۷۸۹٫"))


def ghazal(poet: str, number: str) -> str:
    """The set's own numbering; it marks some ghazals with an x."""
    plain = number.lstrip("0")
    return f"{POETS[poet]}، غزل {urdu_digits(plain.removesuffix('x'))}" + (
        " ایکس" if plain.endswith("x") else ""
    )


def share(part: float, whole: float) -> float:
    """Percentage, to one decimal."""
    return round(100 * part / whole, 1) if whole else 0.0
