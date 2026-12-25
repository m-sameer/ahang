"""Every address the pages link to outside this site, and the links of the footer."""

from __future__ import annotations

REPOSITORY = "https://github.com/m-sameer/ahang"
AUTHOR = "https://github.com/m-sameer"
ISSUES = f"{REPOSITORY}/issues"
LICENSE = f"{REPOSITORY}/blob/main/LICENSE"
CHANGES = f"{REPOSITORY}/blob/main/docs/CHANGELOG.md"
MCP = f"{REPOSITORY}#mcp-server"
API = f"{REPOSITORY}#json-api"

NUSAKH = "https://github.com/m-sameer/nusakh"
GHALIB = "https://saadatm.github.io/ghalib/"
IQBAL = "https://iqbalcyberlibrary.net/txt/2332.txt"
PRITCHETT = "https://franpritchett.com/"
NIGAR = "https://github.com/tariquesani/aruuz-nigar"
CORE = "https://github.com/sayedzeeshan/Aruuz-Core"
ARUUZ = "https://aruuz.com"
GULZAR = "https://github.com/simoncozens/Gulzar"
HTMX = "https://htmx.org"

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
            (NUSAKH, "نسخ: غالبؔ اور اقبالؔ کا متن"),
            (PRITCHETT, "فرانسس پریچٹ"),
            (NIGAR, "عروض نگار"),
            (ARUUZ, "عروض ڈاٹ کام"),
        ),
    ),
)
