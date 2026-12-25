"""What the home page draws to teach the theory.  The pieces are written here; feet,
meters, licenses and faults come from the engine, and tests hold the two together."""

from __future__ import annotations

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from math import cos, pi, sin

from aruuz.core import LicenseKind, Meter, QafiyaFaultKind

from ..bootstrap import Form, Services
from ..golden import GoldenLine
from ..rhymes import find_qafiya
from . import labels
from .qafiya_view import FaultView, GroupView, qafiya_view
from .taqti import Taqti, taqti
from .view import FootView, feet_view

type Weights = tuple[int, ...]

# One couplet, syllable by syllable: by foot, the first line over the second.
SHER = (
    "ہزاروں خواہشیں ایسی کہ ہر خواہش پہ دم نکلے",
    "بہت نکلے مرے ارمان لیکن پھر بھی کم نکلے",
)
SHER_SYLLABLES = (
    (("ہَ", "زا", "روں", "خوا"), ("بَ", "ہُت", "نِک", "لے")),
    (("ہِ", "شیں", "اے", "سی"), ("مِ", "رے", "اَر", "ما")),
    (("کِ", "ہر", "خوا", "ہِش"), ("نَ", "لے", "کِن", "پھر")),
    (("پَ", "دَم", "نِک", "لے"), ("بھِ", "کَم", "نِک", "لے")),
)
SHER_FOOT: Weights = (1, 2, 2, 2)

WORDS: tuple[tuple[str, tuple[str, ...], Weights], ...] = (
    ("دل", ("دِل",), (2,)),
    ("غزل", ("غَ", "زَل"), (1, 2)),
    ("شاعر", ("شا", "عِر"), (2, 2)),
    ("محبت", ("مُ", "حَب", "بَت"), (1, 2, 2)),
    ("زندگی", ("زِن", "دَ", "گی"), (2, 1, 2)),
    ("کتاب", ("کِ", "تا", "ب"), (1, 2, 1)),
)


@dataclass(frozen=True)
class Unit:
    """A sabab or a watad."""

    slug: str
    name: str
    meaning: str
    weights: Weights

    @property
    def family(self) -> str:
        return self.slug.partition("_")[0]


UNITS = {
    unit.slug: unit
    for unit in (
        Unit("sabab_khafif", "سببِ خفیف", "دو حرف: پہلا متحرک، دوسرا ساکن", (2,)),
        Unit("sabab_thaqil", "سببِ ثقیل", "دو حرف: دونوں متحرک", (1, 1)),
        Unit("watad_majmu", "وتدِ مجموع", "تین حرف: دو متحرک، پھر ایک ساکن", (1, 2)),
        Unit("watad_mafruq", "وتدِ مفروق", "تین حرف: متحرک، ساکن، متحرک", (2, 1)),
    )
}
# The eight original feet, by the name the engine gives them, cut into their units.
ARKAN: dict[str, tuple[tuple[str, str], ...]] = {
    "faʿūlun": (("فعو", "watad_majmu"), ("لن", "sabab_khafif")),
    "fāʿilun": (("فا", "sabab_khafif"), ("علن", "watad_majmu")),
    "mafāʿīlun": (("مفا", "watad_majmu"), ("عی", "sabab_khafif"), ("لن", "sabab_khafif")),
    "fāʿilātun": (("فا", "sabab_khafif"), ("علا", "watad_majmu"), ("تن", "sabab_khafif")),
    "mustafʿilun": (("مس", "sabab_khafif"), ("تف", "sabab_khafif"), ("علن", "watad_majmu")),
    "mutafāʿilun": (("مُتَ", "sabab_thaqil"), ("فا", "sabab_khafif"), ("علن", "watad_majmu")),
    "mufāʿalatun": (("مفا", "watad_majmu"), ("عِلَ", "sabab_thaqil"), ("تن", "sabab_khafif")),
    "mafʿūlātu": (("مف", "sabab_khafif"), ("عو", "sabab_khafif"), ("لاتُ", "watad_mafruq")),
}

# Units round a ring: read from another of them, they make the foot of another bahr.
RINGS: tuple[tuple[tuple[tuple[str, str], ...], tuple[tuple[str, str], ...]], ...] = (
    (
        ARKAN["mafāʿīlun"],
        (("ہزج", "mafāʿīlun"), ("رجز", "mustafʿilun"), ("رمل", "fāʿilātun")),
    ),
    (ARKAN["faʿūlun"], (("متقارب", "faʿūlun"), ("متدارک", "fāʿilun"))),
)

METER = "mudari_musamman_akhrab_makfuf_mahzuf"
METER_BASE = ("mafāʿīlun", "fāʿilātun") * 2
METER_LINE = "دل سے تری نگاہ جگر تک اتر گئی"
METER_NAME = (  # how the name is read
    ("مضارع", "بحر کا نام: مفاعیلن اور فاعلاتن باری باری"),
    ("مثمن", "شعر میں آٹھ رکن، یعنی مصرعے میں چار"),
    ("اخرب", "پہلے رکن میں خرب"),
    ("مکفوف", "بیچ کے رکنوں میں کف"),
    ("محذوف", "آخری رکن میں حذف"),
)
LENGTHS = (("مربع", 2), ("مسدس", 3), ("مثمن", 4))  # feet in a line

ZIHAFAT = (  # zihaf, the foot it changes, what it becomes, how
    ("khabn", "fāʿilātun", "faʿilātun", "دوسرا حرف، جو ساکن ہے، گر جاتا ہے"),
    ("tayy", "mustafʿilun", "muftaʿilun", "چوتھا حرف، جو ساکن ہے، گر جاتا ہے"),
    ("qabd", "mafāʿīlun", "mafāʿilun", "پانچواں حرف، جو ساکن ہے، گر جاتا ہے"),
    ("kaff", "mafāʿīlun", "mafāʿīlu", "ساتواں حرف، جو ساکن ہے، گر جاتا ہے"),
    ("hadhf", "mafāʿīlun", "faʿūlun", "آخر کا سببِ خفیف گر جاتا ہے"),
    ("kharb", "mafāʿīlun", "mafʿūlu", "پہلا اور ساتواں حرف دونوں گر جاتے ہیں"),
)

ROWS = (  # of a taqti, from the top
    ("الفاظ", "مصرعے کے لفظ، جیسے لکھے گئے"),
    ("ہجے", "ہر ہجے کے حروف، جیسے بولے جاتے ہیں؛ باریک لکیر سے نیا لفظ شروع ہوتا ہے"),
    ("تقطیع", "ہر ہجے کا وزن: = بلند ہے اور - کوتاہ"),
    ("ارکان", "بحر کے رکن، باری باری دو رنگوں میں"),
)

LICENSED = (  # a license, a line that shows it, and what to see there
    (
        LicenseKind.ISQAT_E_HARF,
        "کون جیتا ہے تری زلف کے سر ہونے تک",
        "«ہے» اور «کے» لکھے پورے جاتے ہیں مگر یہاں کوتاہ پڑھے جاتے ہیں۔ یہ اسقاطِ حرف ہے۔",
    ),
    (
        LicenseKind.IZAFAT,
        "نقش فریادی ہے کس کی شوخیٔ تحریر کا",
        "«شوخیٔ تحریر» میں اضافت کی زیر ایک ہجا بڑھا دیتی ہے۔",
    ),
    (
        LicenseKind.HE_E_MUKHTAFI,
        "پردہ چھوڑا ہے وہ اس نے کہ اٹھائے نہ بنے",
        "«پردہ» کے آخر کی ہ بولی نہیں جاتی، اس لیے «دہ» یہاں کوتاہ ہے۔ یہ ہائے مختفی ہے۔",
    ),
    (
        LicenseKind.WAW_E_ATF,
        "ہوتا ہے شب و روز تماشا مرے آگے",
        "«شب و روز» میں واو پچھلے لفظ سے مل کر «شبو» بن جاتا ہے۔ یہ واوِ عطف ہے۔",
    ),
    (
        LicenseKind.WORD_GRAFTING,
        "پھر اس انداز سے بہار آئی",
        "«بہار آئی» کا رے اگلے الف سے مل جاتا ہے: «بہا رائی»۔ یہ الفِ وصل ہے۔",
    ),
)

RHYMED = (
    "نقش فریادی ہے کس کی شوخیٔ تحریر کا",
    "کاغذی ہے پیرہن ہر پیکرِ تصویر کا",
)
ANATOMY = (("نور", "دور"), ("دوست", "پوست"), ("درد", "سرد"), ("کامل", "شامل"), ("یاری", "زاری"))

FAULTY: tuple[tuple[QafiyaFaultKind, tuple[str, ...], str], ...] = (
    (
        QafiyaFaultKind.ITA,
        ("دردمند", "حاجتمند"),
        "«مند» دونوں میں ایک ہی لاحقہ ہے۔ اسے ہٹا دیں تو «درد» اور «حاجت» ہم قافیہ نہیں رہتے۔",
    ),
    (
        QafiyaFaultKind.SHAYGAN,
        ("یاراں", "رنداں"),
        "یہ بھی ایطا ہے، مگر جمع کی علامت سے۔ «اں» ہٹا دیں تو «یار» اور «رند» بچتے ہیں۔",
    ),
    (
        QafiyaFaultKind.SINAD,
        ("نار", "نور"),
        "حرفِ روی رے ہے، مگر اس سے پہلے ایک جگہ الف ہے اور دوسری جگہ واو۔",
    ),
    (
        QafiyaFaultKind.IQWA,
        ("قَلَمِ", "اَلَمُ"),
        "حرفِ روی میم ہے، مگر ایک جگہ اس پر زیر ہے اور دوسری جگہ پیش۔",
    ),
    (
        QafiyaFaultKind.IKFA,
        ("کتاب", "آپ"),
        "آواز ملتی جلتی ہے، مگر حرفِ روی ایک جگہ بے ہے اور دوسری جگہ پے۔",
    ),
    (
        QafiyaFaultKind.GHULU,
        ("نظر", "جگر", "اثرِ"),
        "رے پہلے دو لفظوں میں ساکن ہے، اور تیسرے میں اس پر زیر ہے۔",
    ),
)

EXTRA_WORD = "کون جیتا ہے تو تری زلف کے سر ہونے تک"
EXTRA_WORD_METER = "ramal_musamman_makhbun_mahzuf"
# Two lines of one meter, cut at the pause: one stops between phrases, one inside one.
PAUSE_KEPT = ("دل ہی تو ہے نہ سنگ و خشت", "درد سے بھر نہ آئے کیوں")
PAUSE_LOST = ("حُسنِ ازل کہ پردۀ", "لالہ و گُل میں ہے نہاں")

_MOST_USED = 8


@dataclass(frozen=True)
class Arc:
    text: str
    family: str
    path: str
    x: float
    y: float
    start: tuple[float, float]


@dataclass(frozen=True)
class Ring:
    arcs: tuple[Arc, ...]
    readings: tuple[tuple[str, str, tuple[tuple[str, str], ...]], ...]  # bahr, foot, pieces


@dataclass(frozen=True)
class Changed:
    name: str
    before: tuple[str, Weights]
    after: tuple[str, Weights]
    how: str


@dataclass(frozen=True)
class Fault:
    shown: FaultView
    words: tuple[str, ...]
    why: str


@dataclass(frozen=True)
class Guide:
    arkan: tuple[tuple[str, Weights, tuple[tuple[str, Unit], ...]], ...]
    rings: tuple[Ring, ...]
    meter: Meter
    base: tuple[tuple[str, Weights], ...]
    feet: tuple[FootView, ...]
    line: Taqti
    zihafat: tuple[Changed, ...]
    licensed: tuple[tuple[Taqti, str], ...]
    rhyme: GroupView
    rhymed: tuple[tuple[tuple[str, str], ...], ...]
    anatomy: tuple[tuple[str, tuple[tuple[str, str], ...]], ...]
    faults: tuple[Fault, ...]
    broken: Taqti
    used: tuple[tuple[Meter, int], ...]  # the commonest meters, by ghazals
    ghazals: int


def build_guide(services: Services, golden: Sequence[GoldenLine] = ()) -> Guide:
    names, weights = services.terms.rukn_names, services.terms.rukn_weights
    foot = {rukn: (names[rukn], weights[rukn]) for rukn in names}
    meter = services.registry.by_slug(METER)
    rhyme = qafiya_view(find_qafiya(services.qafiya, RHYMED, Form.GHAZAL))
    first = {(line.poet, line.ghazal): line.expected[0].slug for line in golden}
    return Guide(
        arkan=tuple(
            (*foot[rukn], tuple((text, UNITS[unit]) for text, unit in parts))
            for rukn, parts in ARKAN.items()
        ),
        rings=tuple(_ring(parts, starts, services) for parts, starts in RINGS),
        meter=meter,
        base=tuple(foot[rukn] for rukn in METER_BASE),
        feet=tuple(feet_view(meter, services.terms)),
        line=_scanned(services, METER_LINE),
        zihafat=tuple(
            Changed(services.terms.zihaf_names[slug], foot[before], foot[after], how)
            for slug, before, after, how in ZIHAFAT
        ),
        licensed=tuple((_scanned(services, line), note) for _, line, note in LICENSED),
        rhyme=rhyme.groups[0],
        rhymed=rhyme.lines,
        anatomy=tuple((" ، ".join(words), _letters(services, words)) for words in ANATOMY),
        faults=tuple(
            Fault(_rhyme(services, words).faults[0], words, why) for _, words, why in FAULTY
        ),
        broken=_against(services, EXTRA_WORD, EXTRA_WORD_METER),
        used=tuple(
            (services.registry.by_slug(slug), count)
            for slug, count in Counter(first.values()).most_common(_MOST_USED)
        ),
        ghazals=len(first),
    )


def _scanned(services: Services, line: str) -> Taqti:
    result = services.engine.scan(line, services.config)
    return taqti(result.line, result.candidates[0], services.terms)


def _against(services: Services, line: str, slug: str) -> Taqti:
    result = services.islah([line], slug, False).lines[0].result
    return taqti(result.line, result.candidates[0], services.terms)


def as_ghazal(words: Sequence[str]) -> list[str]:
    """Words where a ghazal rhymes: lines one and two, then every other line."""
    return [*words[:2], *(line for word in words[2:] for line in (words[0], word))]


def _rhyme(services: Services, words: Sequence[str]) -> GroupView:
    return qafiya_view(find_qafiya(services.qafiya, as_ghazal(words), Form.GHAZAL)).groups[0]


def _letters(services: Services, words: Sequence[str]) -> tuple[tuple[str, str], ...]:
    """The letters of the rhyme from the first to the last, each with its name."""
    order = tuple(labels.LETTERS.values())
    return tuple(sorted(_rhyme(services, words).letters, key=lambda pair: order.index(pair[0])))


def _ring(
    parts: Sequence[tuple[str, str]], starts: Sequence[tuple[str, str]], services: Services
) -> Ring:
    """Each unit as long as its letters; it runs leftward from the top, as one reads."""
    sizes = [3 if UNITS[unit].family == "watad" else 2 for _, unit in parts]
    arcs: list[Arc] = []
    at = 0
    for (text, unit), size in zip(parts, sizes, strict=True):
        begin, end = (2 * pi * n / sum(sizes) for n in (at, at + size))
        middle, large = (begin + end) / 2, int(end - begin > pi)
        (ax, ay), (bx, by) = _point(begin + 0.04, 75), _point(end - 0.04, 75)
        arcs.append(
            Arc(
                text,
                UNITS[unit].family,
                f"M{ax} {ay}A75 75 0 {large} 0 {bx} {by}",
                *_point(middle, 75),
                _point(begin, 75),
            )
        )
        at += size
    readings = tuple(
        (
            bahr,
            services.terms.rukn_names[rukn],
            tuple((text, UNITS[unit].family) for text, unit in (*parts[i:], *parts[:i])),
        )
        for i, (bahr, rukn) in enumerate(starts)
    )
    return Ring(tuple(arcs), readings)


def _point(angle: float, radius: float) -> tuple[float, float]:
    return round(100 - radius * sin(angle), 1), round(100 - radius * cos(angle), 1)
