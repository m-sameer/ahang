"""The five circles of Khalil, drawn for the guide.  A circle is a round of sababs and
watads; begun at each of them in turn, it gives the feet of another bahr.  Tests hold the
circles against ``data/buhur.yaml``."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from math import cos, pi, sin

type Pieces = tuple[tuple[str, str], ...]  # what is written, and the slug of its unit

_S, _T, _M, _F = "sabab_khafif", "sabab_thaqil", "watad_majmu", "watad_mafruq"

# The feet of the circles, cut into their units.  Two are cut in two ways: they sound
# alike, and in the fourth circle their watad lies elsewhere.
FEET: dict[str, Pieces] = {
    "فعولن": (("فعو", _M), ("لن", _S)),
    "فاعلن": (("فا", _S), ("علن", _M)),
    "مفاعیلن": (("مفا", _M), ("عی", _S), ("لن", _S)),
    "فاعلاتن": (("فا", _S), ("علا", _M), ("تن", _S)),
    "مستفعلن": (("مس", _S), ("تف", _S), ("علن", _M)),
    "متفاعلن": (("مُتَ", _T), ("فا", _S), ("علن", _M)),
    "مفاعلتن": (("مفا", _M), ("عِلَ", _T), ("تن", _S)),
    "مفعولاتُ": (("مف", _S), ("عو", _S), ("لاتُ", _F)),
    "مس تفعِ لن": (("مس", _S), ("تفعِ", _F), ("لن", _S)),
    "فاعِ لا تن": (("فاعِ", _F), ("لا", _S), ("تن", _S)),
    "فاعلاتُکَ": (("فا", _S), ("علا", _M), ("تُکَ", _T)),
}


@dataclass(frozen=True)
class Reading:
    """What the circle gives from one of its units; no ``bahr`` if no one uses it."""

    bahr: str
    feet: tuple[str, ...]

    @property
    def pieces(self) -> Pieces:
        return tuple(piece for foot in self.feet for piece in FEET[foot])


@dataclass(frozen=True)
class Circle:
    name: str
    meaning: str
    why: str
    readings: tuple[Reading, ...]  # one for each unit, from the top on

    @property
    def pieces(self) -> Pieces:
        return self.readings[0].pieces


CIRCLES = (
    Circle(
        "مجتلبہ",
        "لایا ہوا",
        "اس کے رکن پہلے دائرے سے لائے گئے ہیں۔ "
        "غالبؔ اور اقبالؔ کی آدھی سے زیادہ نظمیں اسی کی بحروں میں ہیں۔",
        (
            Reading("ہزج", ("مفاعیلن",)),
            Reading("رجز", ("مستفعلن",)),
            Reading("رمل", ("فاعلاتن",)),
        ),
    ),
    Circle(
        "متفقہ",
        "ایک سا",
        "سب رکن پانچ حرف کے ہیں۔",
        (Reading("متقارب", ("فعولن",)), Reading("متدارک", ("فاعلن",))),
    ),
    Circle(
        "مؤتلفہ",
        "ملا جلا",
        "سب رکن سات حرف کے ہیں، اور ہر ایک میں سببِ ثقیل ہے۔",
        (
            Reading("وافر", ("مفاعلتن",)),
            Reading("کامل", ("متفاعلن",)),
            Reading("", ("فاعلاتُکَ",)),
        ),
    ),
    Circle(
        "مختلفہ",
        "الگ الگ",
        "کچھ رکن پانچ حرف کے ہیں اور کچھ سات کے۔",
        (
            Reading("طویل", ("فعولن", "مفاعیلن")),
            Reading("مدید", ("فاعلاتن", "فاعلن")),
            Reading("", ("مفاعیلن", "فعولن")),
            Reading("بسیط", ("مستفعلن", "فاعلن")),
            Reading("", ("فاعلن", "فاعلاتن")),
        ),
    ),
    Circle(
        "مشتبہہ",
        "ملتا جلتا",
        "اس میں ایسے رکن ہیں جو سننے میں ایک ہیں اور بناوٹ میں الگ: «مستفعلن» اور «مس تفعِ لن»۔ "
        "وتدِ مفروق صرف اسی دائرے میں آتا ہے۔",
        (
            Reading("سریع", ("مستفعلن", "مستفعلن", "مفعولاتُ")),
            Reading("جدید", ("فاعلاتن", "فاعلاتن", "مس تفعِ لن")),
            Reading("قریب", ("مفاعیلن", "مفاعیلن", "فاعِ لا تن")),
            Reading("منسرح", ("مستفعلن", "مفعولاتُ", "مستفعلن")),
            Reading("خفیف", ("فاعلاتن", "مس تفعِ لن", "فاعلاتن")),
            Reading("مضارع", ("مفاعیلن", "فاعِ لا تن", "مفاعیلن")),
            Reading("مقتضب", ("مفعولاتُ", "مستفعلن", "مستفعلن")),
            Reading("مجتث", ("مس تفعِ لن", "فاعلاتن", "فاعلاتن")),
            Reading("مشاکل", ("فاعِ لا تن", "مفاعیلن", "مفاعیلن")),
        ),
    ),
)


@dataclass(frozen=True)
class Arc:
    text: str
    family: str
    path: str
    x: float
    y: float
    start: tuple[float, float]


@dataclass(frozen=True)
class Box:
    """A unit on a strip."""

    text: str
    family: str
    x: int
    width: int


@dataclass(frozen=True)
class Window:
    """One foot, cut out of a strip on which it is said again and again."""

    reading: Reading
    boxes: tuple[Box, ...]
    x: int
    width: int


def family(unit: str) -> str:
    return unit.partition("_")[0]


def _size(unit: str) -> int:
    return 3 if family(unit) == "watad" else 2


_LETTER, _RIGHT = 17, 356


def strip(pieces: Pieces, skipped: int = 0) -> tuple[Box, ...]:
    """The pieces from right to left, each as wide as its letters, after ``skipped``."""
    boxes: list[Box] = []
    at = skipped
    for text, unit in pieces:
        at += _size(unit)
        boxes.append(
            Box(text, family(unit), _RIGHT - at * _LETTER, _size(unit) * _LETTER)
        )
    return tuple(boxes)


def windows(circle: Circle) -> tuple[Window, ...]:
    found: list[Window] = []
    at = 0
    for reading, (_, unit) in zip(circle.readings, circle.pieces, strict=True):
        boxes = strip(reading.pieces, at)
        width = sum(box.width for box in boxes)
        found.append(Window(reading, boxes, boxes[-1].x, width))
        at += _size(unit)
    return tuple(found)


def bent(pieces: Sequence[tuple[str, str]], turn: float) -> tuple[Arc, ...]:
    """A strip bent over the top until it fills ``turn`` of the round.  It still begins on
    the right, and closes at the bottom."""
    return arcs(pieces, -pi * turn, turn)


def arcs(
    pieces: Sequence[tuple[str, str]], first: float = 0, turn: float = 1
) -> tuple[Arc, ...]:
    """Each unit as long as its letters; it runs leftward from the top, as one reads."""
    total = sum(_size(unit) for _, unit in pieces)
    drawn: list[Arc] = []
    at = 0
    for text, unit in pieces:
        begin, end = (first + 2 * pi * turn * n / total for n in (at, at + _size(unit)))
        middle, large = (begin + end) / 2, int(end - begin > pi)
        (ax, ay), (bx, by) = _point(begin + 0.03, 75), _point(end - 0.03, 75)
        drawn.append(
            Arc(
                text,
                family(unit),
                f"M{ax} {ay}A75 75 0 {large} 0 {bx} {by}",
                *_point(middle, 75),
                _point(begin, 97),
            )
        )
        at += _size(unit)
    return tuple(drawn)


def _point(angle: float, radius: float) -> tuple[float, float]:
    return round(110 - radius * sin(angle), 1), round(110 - radius * cos(angle), 1)
