"""The layout of the Urdu keyboard: each letter on the Latin key it sounds like.

The keyboard on the page, the typing of a Latin keyboard and the map for
reference are all drawn from here.
"""

from __future__ import annotations

from dataclasses import dataclass

# What the signs are called, for the map and for a screen reader.
NAMES = {
    "َ": "زبر",
    "ِ": "زیر",
    "ُ": "پیش",
    "ْ": "جزم",
    "ّ": "تشدید",
    "ٰ": "کھڑا زبر",
    "ً": "دو زبر",
    "ٔ": "اوپر کا ہمزہ",
    "ء": "ہمزہ",
    "،": "سکتہ",
    "؛": "وقفہ",
    "۔": "ختمہ",
    "؟": "سوالیہ نشان",
}


@dataclass(frozen=True)
class Key:
    latin: str
    char: str
    shifted: str
    shifted_latin: str

    @property
    def name(self) -> str:
        return NAMES.get(self.char, self.char)

    @property
    def shifted_name(self) -> str:
        return NAMES.get(self.shifted, self.shifted)


def _row(latin: str, chars: str, shifted: str) -> tuple[Key, ...]:
    each = zip(latin, chars.split(), shifted.split(), strict=True)
    return tuple(Key(key, char, other, key.upper()) for key, char, other in each)


ROWS = (
    _row("qwertyuiop", "ق و ع ر ت ے ء ی ہ پ", "ْ ّ ٰ ڑ ٹ َ ئ ِ ۃ ُ"),
    _row("asdfghjkl", "ا س د ف گ ح ج ک ل", "آ ص ڈ ؤ غ ھ ض خ ً"),
    _row("zxcvbnm", "ز ش چ ط ب ن م", "ذ ژ ث ظ ٔ ں ۂ"),
)
COMMA = Key(",", "،", "؛", ";")
STOP = Key(".", "۔", "؟", "?")
SIGNS = (COMMA, STOP)
