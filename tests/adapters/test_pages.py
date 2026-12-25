"""Web pages: Urdu only, right to left, and true to the poet's text."""

from __future__ import annotations

import re
from html import unescape
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from aruuz.adapters import web
from aruuz.adapters.bootstrap import Services
from aruuz.adapters.corpus import Corpus
from aruuz.adapters.web import keys, links
from aruuz.adapters.web.app import create_app
from aruuz.adapters.web.labels import urdu_digits
from aruuz.adapters.web.taqti import pieces
from aruuz.core import LicenseKind
from aruuz.core.models import CharSpan

from .conftest import AAH, AMBIGUOUS, INSERTED, KAUN, LOCAL, NEAR_MISS, RAMAL_POEM, RESTORED, STRAY

CSS = Path(web.__file__).parent / "static" / "css"
SLUG = "ramal_musamman_makhbun_mahzuf"
PAGES = [
    "/",
    "/taqti",
    "/qafiya",
    "/islah",
    "/buhur",
    f"/buhur/{SLUG}",
    "/kalam",
    "/kalam/ghalib",
    "/kalam/ghalib/p-1",
    "/kalam/ghalib/masail",
    "/kalam/tajziya",
    "/kalam/tajziya?kitab=ghalib",
    "/tareeqa",
    "/tarqeema",
    "/no-such-page",
]


def visible(html: str) -> str:
    """The text a reader sees or hears, without markup."""
    html = re.sub(r"(?s)<(script|style|code|kbd)\b.*?</\1>", " ", html)
    spoken = " ".join(re.findall(r'(?:aria-label|title|placeholder|alt)="([^"]*)"', html))
    return unescape(re.sub(r"(?s)<[^>]+>", " ", html) + " " + spoken)


@pytest.mark.parametrize("path", PAGES)
def test_pages_are_in_urdu_only(client: TestClient, path: str) -> None:
    html = client.get(path).text
    assert '<html lang="ur" dir="rtl">' in html
    assert re.findall(r"[A-Za-z]+", visible(html)) == []


@pytest.mark.parametrize("path", PAGES)
def test_pages_load_nothing_from_elsewhere(client: TestClient, path: str) -> None:
    response = client.get(path)
    # A link may lead away; nothing the page itself needs may come from there.
    loaded = re.sub(r"<a [^>]*>", "", response.text)
    assert not re.findall(r'(?:src|href|action)="(?:https?:)?//', loaded)
    assert "default-src 'self'" in response.headers["content-security-policy"]


def test_static_files_are_served(client: TestClient) -> None:
    html = client.get("/").text
    for url in re.findall(r'(?:src|href)="(/static/[^"]+)"', html):
        assert client.get(url).status_code == 200, url


def test_scan_shows_the_line_its_feet_and_its_meter(client: TestClient) -> None:
    html = client.post("/taqti", data={"text": AAH}).text
    assert "رمل مثمن مخبون محذوف" in html
    assert AAH in visible(html).replace("\n", "")
    assert "<html" in html


def test_htmx_gets_only_the_result(client: TestClient) -> None:
    html = client.post("/taqti", data={"text": AAH}, headers={"HX-Request": "true"}).text
    assert "<html" not in html
    assert "رمل" in html


def test_the_cells_of_a_taqti_line_up(client: TestClient) -> None:
    html = client.post("/taqti", data={"text": f"{AAH}\n{KAUN}"}).text
    tables = re.findall(r'(?s)<table class="taqti.*?</table>', html)
    assert len(tables) == 2
    for table in tables:
        rows = re.findall(r"(?s)<tr.*?</tr>", table)
        widths = {
            sum(int(n or 1) for n in re.findall(r'<t[dh](?:[^>]*?colspan="(\d+)")?', row))
            for row in rows
        }
        assert len(widths) == 1


def test_a_taqti_shows_the_letters_of_each_syllable(client: TestClient) -> None:
    html = client.post("/taqti", data={"text": AAH}).text
    row = re.findall(r'(?s)<tr class="syllables">(.*?)</tr>', html)[0]
    row = re.sub(r'<span class="unseen">.*?</span>', "", row)
    cells = [re.sub(r"<[^>]+>", "", c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row)]
    assert " ".join(cells) == "آ ہ کو چا ہ یے اک عم ر ا ثر ہو نے تک"


def test_a_near_miss_marks_the_word_and_names_the_nearest(client: TestClient) -> None:
    html = client.post("/taqti", data={"text": NEAR_MISS}).text
    assert "<mark" in html
    assert "ہزج" in html
    # The raw line survives the highlighting untouched.
    line = re.search(r'(?s)<span class="misra">(.*?)</span>', html)
    assert line and re.sub(r"<[^>]+>", "", line[1]).strip() == NEAR_MISS


def test_pasted_html_is_escaped(client: TestClient) -> None:
    text = f'<script>alert(1)</script> {AAH} "><img src=x onerror=alert(1)>'
    html = client.post("/taqti", data={"text": text}).text
    assert "<script>alert" not in html
    assert "<img" not in html


def test_empty_or_oversized_input_explains_itself(client: TestClient) -> None:
    for text in ("", "   ", "ا" * 5000):
        response = client.post("/taqti", data={"text": text})
        assert response.status_code == 422
        assert 'role="alert"' in response.text


def test_meter_page_shows_the_derivation(client: TestClient) -> None:
    text = visible(client.get(f"/buhur/{SLUG}").text)
    assert "خبن" in text
    assert "حذف" in text


def test_corpus_pages(client: TestClient) -> None:
    book = client.get("/kalam/ghalib").text
    assert "آہ کو چاہیے" in book
    assert "خمسہ" in book  # lines outside a poem are listed under their source
    poem = client.get("/kalam/ghalib/p-1").text
    assert "رمل مثمن مخبون محذوف" in poem
    for path in ("/kalam/iqbal", "/kalam/nobody", "/kalam/ghalib/nothing"):
        assert client.get(path).status_code == 404


def test_problem_lines_can_be_filtered(client: TestClient) -> None:
    unmatched = client.get("/kalam/ghalib/masail?qism=bebahr").text
    assert "ہزاروں" in unmatched
    assert "نقش فریادی" not in unmatched
    other = client.get("/kalam/ghalib/masail?qism=mukhtalif").text
    assert "نقش" in other
    assert "ہزاروں" not in other
    assert client.get("/kalam/ghalib/masail?qism=x").status_code == 422


def test_without_a_corpus_the_page_says_how_to_get_it(services: Services) -> None:
    with TestClient(create_app(services, Corpus(books=())), base_url=LOCAL) as client:
        response = client.get("/kalam")
        assert response.status_code == 200
        assert "scripts/fetch_corpus.py" in response.text


def test_a_corrupt_line_is_shown_with_the_line_restored(client: TestClient) -> None:
    html = client.get("/kalam/ghalib/p-1").text
    assert f"درست مصرع: {RESTORED}" in html
    assert html.count("درست مصرع") == 1


def test_every_page_says_where_its_results_come_from(client: TestClient) -> None:
    for path in PAGES:
        assert '<a href="/tareeqa">' in client.get(path).text, path


def test_the_method_page_explains_the_notation_with_a_line_that_breaks(
    client: TestClient, services: Services
) -> None:
    html = client.get("/tareeqa").text
    assert 'class="off"' in html
    assert urdu_digits(len(services.registry.meters())) in html


def test_a_line_can_be_cited_by_its_number(client: TestClient) -> None:
    html = client.get("/kalam/ghalib/p-1").text
    assert 'href="#misra-2"' in html
    assert 'id="misra-2"' in html


def test_the_evidence_for_a_meter_is_counted(client: TestClient) -> None:
    text = visible(client.post("/taqti", data={"text": f"{AAH}\n{KAUN}\n{NEAR_MISS}"}).text)
    assert "۳ میں سے ۲ مصرعے اس بحر میں ہیں" in text


def test_each_foot_names_the_zihafat_that_made_it(client: TestClient) -> None:
    html = client.get("/buhur/mudari_musamman_akhrab_makfuf_mahzuf").text
    assert re.findall(r'class="zihaf">([^<]*)<', html) == ["خرب", "کف", "کف", "حذف"]


def test_a_meter_leads_to_poems_in_it_and_back(client: TestClient) -> None:
    assert 'href="/kalam/ghalib/p-1"' in client.get(f"/buhur/{SLUG}").text
    listed = client.get(f"/kalam/ghalib?bahr={SLUG}").text
    assert 'href="/kalam/ghalib/p-1"' in listed
    assert 'href="/kalam/ghalib/p-2"' not in listed
    assert client.get("/kalam/ghalib?bahr=sonnet").status_code == 404


def test_one_poem_leads_to_the_next(client: TestClient) -> None:
    first, second = (client.get(f"/kalam/ghalib/p-{n}").text for n in (1, 2))
    assert 'href="/kalam/ghalib/p-2" rel="next"' in first
    assert 'rel="prev"' not in first
    assert 'href="/kalam/ghalib/p-1" rel="prev"' in second


def test_the_styles_define_every_name_they_use() -> None:
    sheets = "".join(p.read_text(encoding="utf-8") for p in sorted(CSS.glob("*.css")))
    defined = set(re.findall(r"(--[\w-]+):", sheets))
    assert set(re.findall(r"var\((--[\w-]+)", sheets)) <= defined
    # Colours are named in one place, so that light and dark stay together.
    others = [p for p in CSS.glob("*.css") if p.name != "tokens.css"]
    assert not any(re.search(r"#[0-9a-f]{3,8}\b", p.read_text(encoding="utf-8")) for p in others)


def test_no_style_is_left_unused(client: TestClient) -> None:
    folder = CSS.parents[1]
    markup = "".join(p.read_text(encoding="utf-8") for p in (folder / "templates").glob("*.html"))
    scripts = "".join(p.read_text(encoding="utf-8") for p in (folder / "static/js").glob("*.js"))
    for sheet in CSS.glob("*.css"):
        text = re.sub(r"(?s)/\*.*?\*/|url\(.*?\)", "", sheet.read_text(encoding="utf-8"))
        for name in set(re.findall(r"\.([a-z][\w-]*)", text)):
            assert re.search(rf"\b{name}\b", markup + scripts), f"{sheet.name}: .{name}"


def _luminance(colour: str) -> float:
    parts = [int(colour[i : i + 2], 16) / 255 for i in (1, 3, 5)]
    linear = [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in parts]
    return sum(w * c for w, c in zip((0.2126, 0.7152, 0.0722), linear, strict=True))


@pytest.mark.parametrize("theme", [0, 1])
def test_text_stands_out_from_its_ground(theme: int) -> None:
    text = (CSS / "tokens.css").read_text(encoding="utf-8")
    pairs = re.findall(r"--([\w-]+): light-dark\((#\w{6}), (#\w{6})\)", text)
    colours = {name: (light, dark)[theme] for name, light, dark in pairs}
    colours["on-off"] = "#ffffff"

    def contrast(a: str, b: str) -> float:
        high, low = sorted((_luminance(colours[a]), _luminance(colours[b])), reverse=True)
        return (high + 0.05) / (low + 0.05)

    for ink, grounds in {
        "ink": ("paper", "wash", "foot-0", "foot-1"),
        "ink-soft": ("paper", "wash"),
        "paper": ("ink",),
        "good": ("paper", "good-wash"),
        **{f"license-{n}": ("paper",) for n in range(1, 6)},
        "odd": ("odd-wash",),
        "bad": ("paper", "wash", "bad-wash", "foot-0", "foot-1"),
        "on-off": ("off",),
    }.items():
        for ground in grounds:
            assert contrast(ink, ground) >= 4.5, (ink, ground, contrast(ink, ground))
    for line in ("edge", "accent", "bar-now", "bar-old", "bar-one"):
        assert contrast(line, "paper") >= 3, (line, contrast(line, "paper"))


def test_the_keyboard_has_every_letter_and_no_key_twice(client: TestClient) -> None:
    html = client.get("/taqti").text
    chars = re.findall(r'data-(?:char|shifted)="([^"]*)"', html)
    letters = "آابپتٹثجچحخدڈذرڑزژسشصضطظعغفقکگلمنںوؤہھۂۃءئیے"
    assert set(letters) <= set(chars)
    typed = [c for c in chars if c != " "]
    assert len(typed) == len(set(typed))
    keys = [k for k in re.findall(r'data-(?:shifted-)?key="([^"]*)"', html) if k != " "]
    assert len(keys) == len(set(keys))


def test_the_keyboard_is_offered_wherever_one_writes(client: TestClient) -> None:
    for path in ("/taqti", "/qafiya", "/islah", "/buhur", "/kalam/ghalib"):
        assert "data-keyboard" in client.get(path).text, path


def test_a_license_colours_its_syllable_and_the_legend_names_it(client: TestClient) -> None:
    html = client.post("/taqti", data={"text": f"{AAH}\n{KAUN}"}).text
    legend = re.search(r'(?s)<p class="legend licenses">(.*?)</p>', html)
    assert legend is not None
    named = set(re.findall(r'data-license="([^"]+)"', legend[1]))
    used = set(re.findall(r'<td[^>]*><span class="license" data-license="([^"]+)"', html))
    assert used and named == used
    assert "اسقاطِ حرف" in visible(legend[1])
    assert "<dt>رعایتیں</dt>" not in html


def test_every_license_has_a_colour_and_no_two_common_ones_share_it() -> None:
    css = (CSS / "verse.css").read_text(encoding="utf-8")
    colours = {
        kind: re.findall(rf'&:is\([^{{]*"{kind.value}"[^{{]*{{ color: var\((.*?)\)', css)
        for kind in LicenseKind
    }
    assert all(len(found) == 1 for found in colours.values()), colours
    common = (
        LicenseKind.ISQAT_E_HARF,
        LicenseKind.IZAFAT,
        LicenseKind.HE_E_MUKHTAFI,
        LicenseKind.WORD_GRAFTING,
        LicenseKind.WAW_E_ATF,
    )
    assert len({colours[kind][0] for kind in common}) == len(common)


def test_the_map_shows_every_key(client: TestClient) -> None:
    html = client.get("/tareeqa").text
    shown = re.search(r'(?s)<div class="key-map".*?</section>', html)
    assert shown is not None
    for key in (*(k for row in keys.ROWS for k in row), keys.COMMA, keys.STOP):
        assert key.char in shown[0] and key.shifted in shown[0], key
    assert 'href="/tareeqa#naqsha"' in client.get("/taqti").text


def test_a_ghazal_shows_its_rhyme_in_the_lines_of_its_taqti(client: TestClient) -> None:
    html = client.post("/taqti", data={"text": f"{AAH}\n{KAUN}"}).text
    assert html.count('<span class="qafiya">') == html.count('<span class="radif">') == 2
    assert re.findall(r'<span class="qafiya">([^<]*)<', html) == ["اثر", "سر"]


def test_no_line_of_a_poem_is_printed_twice(client: TestClient) -> None:
    html = client.get("/kalam/ghalib/p-1").text
    assert '<span class="qafiya">' in html
    assert "rhymed" not in html


def test_lines_without_a_common_rhyme_are_left_plain(client: TestClient) -> None:
    html = client.post("/taqti", data={"text": f"{AAH}\nنقش فریادی ہے کس کی شوخیِ تحریر کا"}).text
    assert 'class="qafiya"' not in html
    assert "قافیہ نہیں" not in visible(html)


def test_a_word_may_break_the_meter_and_rhyme() -> None:
    marks = ((CharSpan(3, 6), "off"), (CharSpan(3, 6), "qafiya"), (CharSpan(7, 9), "radif"))
    assert pieces("ab cde fg", marks) == (
        ("ab ", ""),
        ("cde", "off qafiya"),
        (" ", ""),
        ("fg", "radif"),
    )


def test_an_ambiguous_line_names_the_other_meters(client: TestClient) -> None:
    html = client.post("/taqti", data={"text": AMBIGUOUS}).text
    assert "ایک سے زیادہ بحریں ممکن" in html
    assert f'href="/buhur/{SLUG}"' in html
    assert re.findall(r"[A-Za-z]+", visible(html)) == []


def test_a_poem_shows_where_its_lines_break(client: TestClient) -> None:
    html = client.post("/taqti", data={"text": "\n".join([*RAMAL_POEM, INSERTED, STRAY])}).text
    assert "ان میں سے کسی ایک جگہ تبدیلی درکار ہے" in html
    assert html.count("نظم کی بحر کے مقابل") == 2
    assert re.findall(r"[A-Za-z]+", visible(html)) == []


def test_every_page_leads_to_the_colophon_and_the_source(client: TestClient) -> None:
    for path in PAGES:
        html = client.get(path).text
        assert 'href="/tarqeema"' in html, path
        assert f'href="{links.REPOSITORY}"' in html, path


def test_the_links_of_the_footer_on_this_site_work(client: TestClient) -> None:
    for _, group in links.FOOTER:
        for url, _ in group:
            assert url.startswith("https://") or client.get(url).status_code == 200, url
