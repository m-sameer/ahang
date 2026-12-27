"""Every address the pages link to outside this site, and the links of the footer."""

from __future__ import annotations

from urllib.parse import quote

REPOSITORY = "https://github.com/m-sameer/ahang"
AUTHOR = "https://github.com/m-sameer"
ISSUES = f"{REPOSITORY}/issues"
LICENSE = f"{REPOSITORY}/blob/main/LICENSE"
CHANGES = f"{REPOSITORY}/blob/main/docs/CHANGELOG.md"
MCP = f"{REPOSITORY}#mcp-server"
API = f"{REPOSITORY}#json-api"

TASHIH = "https://tashih.sameer.uber.space"
VOLUNTEER = f"{TASHIH}/shamil"

NUSAKH = "https://github.com/m-sameer/nusakh"
GHALIB = "https://saadatm.github.io/ghalib/"
IQBAL = "https://iqbalcyberlibrary.net/txt/2332.txt"
PRITCHETT = "https://franpritchett.com/"
NIGAR = "https://github.com/tariquesani/aruuz-nigar"
CORE = "https://github.com/sayedzeeshan/Aruuz-Core"
ARUUZ = "https://aruuz.com"
GULZAR = "https://github.com/simoncozens/Gulzar"
HTMX = "https://htmx.org"

# Read for the guide; see sources.py.
KHALIL = "https://en.wikipedia.org/wiki/Al-Khalil_ibn_Ahmad_al-Farahidi"
MUTADARIK = "https://ensani.ir/fa/article/download/340444"
THIESEN = "https://archive.org/details/AManualOfClassicalPersianProsody"
BAHR_UL_FASAHAT = "https://www.rekhta.org/ebooks/detail/bahr-ul-fasahat-najmul-ghani-rampuri-ebooks?lang=ur"
METER_BOOK = "https://franpritchett.com/00ghalib/meterbk/00_index.html"
FROLOV = "https://doi.org/10.1163/9789004492455"
IRANICA = "https://www.iranicaonline.org/?p=5944"


def lexicon(word: str) -> str:
    """The page of a root in the collected Arabic dictionaries."""
    return f"https://arabiclexicon.hawramani.com/{quote(word)}/"


FOOTER: tuple[tuple[str, tuple[tuple[str, str], ...]], ...] = (
    (
        "سیکھیے اور برتیے",
        (("/", "رہنما"), ("/taqti", "تقطیع"), ("/qafiya", "قافیہ"), ("/islah", "اصلاح")),
    ),
    (
        "دیکھیے",
        (("/buhur", "بحریں"), ("/kalam", "کلام"), ("/kalam/tajziya", "تجزیہ")),
    ),
    (
        "آہنگ",
        (
            ("/tarqeema", "ترقیمہ"),
            (REPOSITORY, "گٹ ہب پر آہنگ"),
            (ISSUES, "غلطی بتائیے"),
            (CHANGES, "کیا بدلا"),
            (MCP, "مصنوعی ذہانت کے لیے"),
        ),
    ),
    (
        "ماخذ",
        (
            (TASHIH, "تصحیح: نئی کتابیں"),
            (NUSAKH, "نسخ: غالبؔ اور اقبالؔ کا متن"),
            (PRITCHETT, "فرانسس پریچٹ"),
            (NIGAR, "عروض نگار"),
            (ARUUZ, "عروض ڈاٹ کام"),
        ),
    ),
)
