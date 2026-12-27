"""Routes.  Each one parses input, calls a port and shapes the answer."""

from __future__ import annotations

from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager
from http import HTTPStatus
from pathlib import Path
from typing import Annotated, Any
from unicodedata import combining

from fastapi import FastAPI, Request, Response
from fastapi import Form as FormField
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel
from starlette.exceptions import HTTPException
from starlette.middleware.trustedhost import TrustedHostMiddleware

from aruuz import __version__
from aruuz.core import Meter

from ..analysis import Agreement, LineRecord, analyse
from ..bootstrap import Form, Review, Services
from ..corpus import Book, Corpus, Poem
from ..golden import GoldenLine, GoldenReport, Outcome, summarise
from ..legacy import LegacyLine, Verified
from ..limits import InputError, poem_lines, require_words, single_line
from ..poems import PoemScan, review_text, scan_poem
from ..qafiya_golden import QafiyaFigures
from ..reports import CorpusReports, Problem
from ..rhymes import PoemQafiya, find_qafiya, ghazal_qafiya
from ..serialize import (
    islah_to_dict,
    meter_to_dict,
    poem_to_dict,
    qafiya_to_dict,
    result_to_dict,
)
from . import guide, keys, labels, links, sources
from .guide import build_guide
from .islah_view import islah_view, line_of
from .qafiya_view import QafiyaView, qafiya_view
from .view import feet_view, meter_groups, poem_view

_HERE = Path(__file__).parent
_SAMPLE = "آہ کو چاہیے اک عمر اثر ہونے تک\nکون جیتا ہے تری زلف کے سر ہونے تک"
_PAGE_SIZE = 100
_SAMPLE_GHAZAL = """نقش فریادی ہے کس کی شوخیٔ تحریر کا
کاغذی ہے پیرہن ہر پیکرِ تصویر کا
کاو کاوِ سخت جانیہائے تنہائی نہ پوچھ
صبح کرنا شام کا لانا ہے جوئے شیر کا"""
_SAMPLE_DRAFT = """آہ کو چاہیے اک عمر اثر ہونے تک
کون جیتا ہے تو تری زلف کے سر ہونے تک
دام ہر موج میں ہے حلقۂ صد کامِ نہنگ
دیکھیں کیا گزرے ہے قطرے پہ گہر ہونے تک"""
_EXAMPLES = 5  # poems shown for a meter, from each book
_GOLDEN = "/kalam/tajziya/pritchett"
_SECURITY_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; img-src 'self' data:; "
    "base-uri 'none'; form-action 'self'; frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
}


class LineBody(BaseModel):
    line: str


class PoemBody(BaseModel):
    text: str


class IslahBody(PoemBody):
    meter: str | None = None


class QafiyaBody(PoemBody):
    form: Form = Form.GHAZAL


def create_app(
    services: Services,
    corpus: Corpus,
    legacy: Mapping[str, Sequence[LegacyLine]] | None = None,
    verified: Verified | None = None,
    golden: Sequence[GoldenLine] = (),
    rhymes: QafiyaFigures | None = None,
    allowed_hosts: Sequence[str] = ("127.0.0.1", "localhost"),
) -> FastAPI:
    """legacy, verified, golden and rhymes feed the comparison pages, and may be
    missing; allowed_hosts is who may reach this server."""
    reports = CorpusReports(services, corpus, legacy or {})
    scored = GoldenReport(services, golden) if golden else None

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        started = [r for r in (scored, reports) if r is not None]
        for report in started:
            report.start()
        yield
        for report in started:
            report.stop()

    # The interactive API docs load scripts from a CDN, so they stay off.
    app = FastAPI(title="ahang", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=list(allowed_hosts))
    app.mount("/static", StaticFiles(directory=_HERE / "static"), name="static")
    templates = Jinja2Templates(directory=_HERE / "templates")
    templates.env.filters["urdu"] = labels.urdu_digits
    templates.env.globals["terms"] = services.terms
    templates.env.tests["combining"] = combining
    templates.env.globals["labels"] = labels
    templates.env.globals["keys"] = keys
    templates.env.globals["share"] = labels.share
    templates.env.globals["links"] = links
    templates.env.globals["sources"] = sources

    @app.middleware("http")
    async def security_headers(request: Request, call_next: Any) -> Response:
        response = await call_next(request)
        response.headers.update(_SECURITY_HEADERS)
        return response

    _add_error_pages(app, templates)
    _add_api(app, services)
    if scored is not None:  # before the corpus pages, whose paths would match too
        _add_golden(app, services, golden, scored, templates)
    _add_analysis(app, corpus, reports, templates, set(legacy or {}), verified, scored, rhymes)
    _add_qafiya_page(app, services, templates)
    _add_islah_page(app, services, templates)
    _add_guide(app, services, golden, templates)
    _add_pages(app, services, corpus, reports, templates)
    _add_poem_page(app, services, corpus, reports, templates)
    return app


# --- errors -------------------------------------------------------------------


def _add_error_pages(app: FastAPI, templates: Jinja2Templates) -> None:
    def answer(request: Request, status: int, code: str, english: str, urdu: str) -> Response:
        if request.url.path.startswith("/api/"):
            return JSONResponse({"error": {"code": code, "message": english}}, status)
        fragment = "HX-Request" in request.headers
        page = "_alert.html" if fragment else "error.html"
        return templates.TemplateResponse(request, page, {"message": urdu}, status)

    @app.exception_handler(InputError)
    async def bad_text(request: Request, error: InputError) -> Response:
        urdu = labels.ERRORS.get(error.code, labels.BAD_REQUEST)
        return answer(request, 422, error.code, str(error), urdu)

    @app.exception_handler(RequestValidationError)
    async def bad_request(request: Request, error: RequestValidationError) -> Response:
        first = error.errors()[0]
        place = ".".join(str(part) for part in first["loc"])
        return answer(request, 422, "invalid", f"{place}: {first['msg']}", labels.BAD_REQUEST)

    @app.exception_handler(HTTPException)
    async def http_error(request: Request, error: HTTPException) -> Response:
        code = "not_found" if error.status_code == 404 else "http_error"
        urdu = labels.NOT_FOUND if error.status_code == 404 else labels.BAD_REQUEST
        return answer(request, error.status_code, code, str(error.detail), urdu)

    @app.exception_handler(Exception)
    async def failure(request: Request, _: Exception) -> Response:
        response = answer(request, 500, "internal", "the scan failed", labels.FAILED)
        response.headers.update(_SECURITY_HEADERS)  # runs outside the middleware
        return response


def _not_found() -> HTTPException:
    return HTTPException(HTTPStatus.NOT_FOUND, "nothing has this name")


# --- JSON API -----------------------------------------------------------------


def _find_meter(services: Services, slug: str) -> Meter:
    try:
        return services.registry.by_slug(slug)
    except KeyError:
        raise _not_found() from None


def _find_book(corpus: Corpus, slug: str) -> Book:
    book = corpus.book(slug)
    if book is None:
        raise _not_found()
    return book


def _review(services: Services, text: str, slug: str | None, suggest: bool = True) -> Review:
    try:
        return review_text(services, text, slug, suggest)
    except KeyError:
        raise _not_found() from None


def _scan_text(services: Services, text: str) -> PoemScan:
    scanned = scan_poem(services, poem_lines(text))
    require_words(scanned.results)
    return scanned


def _add_api(app: FastAPI, services: Services) -> None:
    terms = services.terms

    @app.post("/api/scan")
    def api_scan(body: LineBody) -> dict[str, Any]:
        result = services.engine.scan(single_line(body.line), services.config)
        require_words([result])
        return result_to_dict(result, terms)

    @app.post("/api/poem")
    def api_poem(body: PoemBody) -> dict[str, Any]:
        scanned = _scan_text(services, body.text)
        return poem_to_dict(scanned.results, scanned.meter, scanned.followed, terms)

    @app.post("/api/qafiya")
    def api_qafiya(body: QafiyaBody) -> dict[str, Any]:
        return qafiya_to_dict(find_qafiya(services.qafiya, poem_lines(body.text), body.form))

    @app.post("/api/islah")
    def api_islah(body: IslahBody) -> dict[str, Any]:
        return islah_to_dict(_review(services, body.text, body.meter), terms)

    @app.get("/api/meters")
    def api_meters() -> dict[str, Any]:
        return {"meters": [meter_to_dict(m, terms) for m in services.registry.meters()]}

    @app.get("/api/meters/{slug}")
    def api_meter(slug: str) -> dict[str, Any]:
        return meter_to_dict(_find_meter(services, slug), terms)


def _page_of[T](lines: Sequence[T], number: int) -> tuple[Sequence[T], int]:
    """The lines on page ``number``, and how many pages there are."""
    pages = max(1, -(-len(lines) // _PAGE_SIZE))
    if not 1 <= number <= pages:
        raise _not_found()
    return lines[(number - 1) * _PAGE_SIZE : number * _PAGE_SIZE], pages


def _rhyme(found: PoemQafiya | None) -> QafiyaView | None:
    return qafiya_view(found) if found else None


def _in_meter(book: Book, reports: CorpusReports, slug: str) -> list[Poem]:
    """The poems of ``book`` in a meter; none until the book has been scanned."""
    report = reports.get(book.slug)
    if report is None:
        return []
    return [
        poem
        for poem in book.poems
        if (meter := report.poems[poem.id].meter) is not None and meter.slug == slug
    ]


# --- pages --------------------------------------------------------------------


def _add_guide(
    app: FastAPI, services: Services, golden: Sequence[GoldenLine], templates: Jinja2Templates
) -> None:
    built = build_guide(services, golden)  # once: it never changes

    @app.get("/")
    def home(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(request, "guide.html", {"g": built, "guide": guide})

    @app.get("/tareeqa")
    def method(request: Request) -> HTMLResponse:
        context = {"example": built.broken, "meters": len(services.registry.meters())}
        return templates.TemplateResponse(request, "method.html", context)

    @app.get("/tarqeema")
    def colophon(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(request, "colophon.html", {"version": __version__})


def _add_pages(
    app: FastAPI,
    services: Services,
    corpus: Corpus,
    reports: CorpusReports,
    templates: Jinja2Templates,
) -> None:
    def page(request: Request, name: str, status: int = 200, **context: Any) -> HTMLResponse:
        return templates.TemplateResponse(request, name, context, status)

    def scan_context(text: str) -> dict[str, Any]:
        scanned = _scan_text(services, text)
        rhyme = _rhyme(ghazal_qafiya(services.qafiya, poem_lines(text)))
        return {
            "lines": poem_view(scanned, services.terms, rhyme),
            "meter": scanned.meter,
            "qafiya": rhyme,
        }

    @app.get("/taqti")
    def sample(request: Request) -> HTMLResponse:
        return page(request, "scan.html", text=_SAMPLE, **scan_context(_SAMPLE))

    @app.post("/taqti")
    def scan(request: Request, text: Annotated[str, FormField()] = "") -> HTMLResponse:
        fragment = "HX-Request" in request.headers
        try:
            context = scan_context(text)
        except InputError as error:
            message = labels.ERRORS.get(error.code, labels.BAD_REQUEST)
            name = "_alert.html" if fragment else "scan.html"
            return page(request, name, 422, text=text, message=message)
        return page(request, "_result.html" if fragment else "scan.html", text=text, **context)

    @app.get("/buhur")
    def meters(request: Request) -> HTMLResponse:
        groups = meter_groups(services.registry.meters())
        contents = [(g.id, g.title, len(g.meters)) for g in groups]
        return page(request, "meters.html", groups=groups, contents=contents)

    @app.get("/buhur/{slug}")
    def meter(request: Request, slug: str) -> HTMLResponse:
        meter = _find_meter(services, slug)
        examples = []
        for book in corpus.books:
            if poems := _in_meter(book, reports, slug):
                examples.append((book, len(poems), poems[:_EXAMPLES]))
        feet = feet_view(meter, services.terms)
        return page(request, "meter.html", meter=meter, feet=feet, examples=examples)

    @app.get("/kalam")
    def books(request: Request) -> HTMLResponse:
        return page(request, "books.html", books=corpus.books)

    @app.get("/kalam/{slug}")
    def book(request: Request, slug: str, bahr: str | None = None) -> HTMLResponse:
        found, meter = _find_book(corpus, slug), _find_meter(services, bahr) if bahr else None
        wanted = {p.id for p in (_in_meter(found, reports, bahr) if bahr else found.poems)}
        parts = [(h, [p for p in poems if p.id in wanted]) for h, poems in found.sections()]
        sections = [(f"hissa-{n}", h, poems) for n, (h, poems) in enumerate(parts, 1) if poems]
        return page(
            request,
            "book.html",
            book=found,
            meter=meter,
            sections=sections,
            contents=[(id, heading, len(poems)) for id, heading, poems in sections],
            report=reports.get(slug),
            Problem=Problem,
        )

    @app.get("/kalam/{slug}/masail")
    def problems(
        request: Request, slug: str, qism: Problem = Problem.UNMATCHED, safha: int = 1
    ) -> HTMLResponse:
        found, report = _find_book(corpus, slug), reports.get(slug)
        lines = report.problems(qism) if report else []
        shown, pages = _page_of(lines, safha)
        return page(
            request,
            "problems.html",
            book=found,
            report=report,
            Problem=Problem,
            kind=qism,
            lines=shown,
            number=safha,
            pages=pages,
        )


def _add_qafiya_page(app: FastAPI, services: Services, templates: Jinja2Templates) -> None:
    def page(
        request: Request, name: str, text: str, form: Form, status: int = 200, **context: Any
    ) -> HTMLResponse:
        context |= {"text": text, "form": form}
        return templates.TemplateResponse(request, name, context, status)

    def found(text: str, form: Form) -> dict[str, Any]:
        return {"found": qafiya_view(find_qafiya(services.qafiya, poem_lines(text), form))}

    @app.get("/qafiya")
    def sample(request: Request) -> HTMLResponse:
        form = Form.GHAZAL
        return page(
            request, "qafiya.html", _SAMPLE_GHAZAL, form, **found(_SAMPLE_GHAZAL, form)
        )

    @app.post("/qafiya")
    def check(
        request: Request,
        text: Annotated[str, FormField()] = "",
        sinf: Annotated[Form, FormField()] = Form.GHAZAL,
    ) -> HTMLResponse:
        fragment = "HX-Request" in request.headers
        try:
            context = found(text, sinf)
        except InputError as error:
            message = labels.ERRORS.get(error.code, labels.BAD_REQUEST)
            name = "_alert.html" if fragment else "qafiya.html"
            return page(request, name, text, sinf, 422, message=message)
        name = "_qafiya_result.html" if fragment else "qafiya.html"
        return page(request, name, text, sinf, **context)


def _add_islah_page(app: FastAPI, services: Services, templates: Jinja2Templates) -> None:
    groups = meter_groups(services.registry.meters())

    def page(
        request: Request, name: str, text: str, bahr: str, status: int = 200, **context: Any
    ) -> HTMLResponse:
        context |= {"text": text, "bahr": bahr, "groups": groups}
        return templates.TemplateResponse(request, name, context, status)

    def found(text: str, bahr: str) -> dict[str, Any]:
        return {"found": islah_view(_review(services, text, bahr, False), services.terms)}

    @app.get("/islah")
    def sample(request: Request) -> HTMLResponse:
        return page(request, "islah.html", _SAMPLE_DRAFT, "", **found(_SAMPLE_DRAFT, ""))

    @app.post("/islah")
    def review(
        request: Request,
        text: Annotated[str, FormField()] = "",
        bahr: Annotated[str, FormField()] = "",
    ) -> HTMLResponse:
        fragment = "HX-Request" in request.headers
        try:
            context = found(text, bahr)
        except InputError as error:
            message = labels.ERRORS.get(error.code, labels.BAD_REQUEST)
            name = "_alert.html" if fragment else "islah.html"
            return page(request, name, text, bahr, 422, message=message)
        return page(
            request, "_islah_result.html" if fragment else "islah.html", text, bahr, **context
        )

    @app.post("/islah/misra")
    def one_line(
        request: Request,
        bahr: Annotated[str, FormField()],
        misra: Annotated[str, FormField()] = "",
        number: Annotated[int, FormField(ge=1)] = 1,
    ) -> HTMLResponse:
        """One line again, in the meter the draft already has, as it is being typed."""
        context: dict[str, Any] = {"number": number}
        try:
            review = _review(services, misra, bahr, False)
            context["each"] = line_of(number, review.lines[0], services.terms)
        except InputError as error:
            context["message"] = labels.ERRORS.get(error.code, labels.BAD_REQUEST)
        return templates.TemplateResponse(request, "_misra.html", context)


def _add_poem_page(
    app: FastAPI,
    services: Services,
    corpus: Corpus,
    reports: CorpusReports,
    templates: Jinja2Templates,
) -> None:
    @app.get("/kalam/{slug}/{poem_id}")
    def poem(request: Request, slug: str, poem_id: str) -> HTMLResponse:
        book = _find_book(corpus, slug)
        found = book.poem(poem_id)
        if found is None:
            raise _not_found()
        at = book.poems.index(found)
        scanned = scan_poem(services, found.lines)
        rhyme = _rhyme(
            find_qafiya(services.qafiya, found.lines, found.form)
            if found.form
            else ghazal_qafiya(services.qafiya, found.lines)
        )
        report = reports.get(slug)
        # Where legacy read a line differently, by line number.
        legacy = {
            r.number: r.legacy_name
            for r in (report.poems[poem_id].records if report else ())
            if r.agreement in (Agreement.DIFFERENT, Agreement.ONLY_LEGACY)
        }
        context = {
            "book": book,
            "poem": found,
            "before": book.poems[at - 1] if at else None,
            "after": book.poems[at + 1] if at + 1 < len(book.poems) else None,
            "lines": poem_view(scanned, services.terms, rhyme),
            "meter": scanned.meter,
            "legacy": legacy,
            "qafiya": rhyme,
        }
        return templates.TemplateResponse(request, "poem.html", context)


# --- comparison and statistics ------------------------------------------------


def _add_analysis(
    app: FastAPI,
    corpus: Corpus,
    reports: CorpusReports,
    templates: Jinja2Templates,
    compared: set[str],
    verified: Verified | None,
    scored: GoldenReport | None,
    rhymes: QafiyaFigures | None,
) -> None:
    def select(slug: str | None) -> tuple[list[Book], list[LineRecord] | None, bool]:
        """Books asked for, their lines (``None`` while scanning), legacy known."""
        books = [_find_book(corpus, slug)] if slug else list(corpus.books)
        done = [reports.get(b.slug) for b in books]
        ready = [r for r in done if r is not None]
        records = [line for r in ready for line in r.records] if len(ready) == len(done) else None
        return books, records, bool(books) and all(b.slug in compared for b in books)

    @app.get("/kalam/tajziya")
    def analysis(request: Request, kitab: str | None = None) -> HTMLResponse:
        books, records, has_legacy = select(kitab)
        context = {
            "all_books": corpus.books,
            "books": books,
            "scope": kitab,
            "has_legacy": has_legacy,
            "verified": verified if not kitab else None,
            "found": analyse(records) if records is not None else None,
            "golden_path": _GOLDEN if scored else None,
            "golden": summarise(scored.records) if scored and scored.records else None,
            "rhymes": rhymes if not kitab else None,
        }
        return templates.TemplateResponse(request, "analysis.html", context)

    if rhymes is not None:

        @app.get("/kalam/tajziya/qafiya")
        def rhyme_misses(request: Request) -> HTMLResponse:
            return templates.TemplateResponse(request, "qafiya_set.html", {"found": rhymes})

    @app.get("/kalam/tajziya/misre")
    def compared_lines(
        request: Request,
        farq: Agreement | None = None,
        lafz: str | None = None,
        kitab: str | None = None,
        safha: int = 1,
    ) -> HTMLResponse:
        _, records, has_legacy = select(kitab)
        if farq and not has_legacy:
            raise _not_found()
        lines = [
            r
            for r in records or []
            if (farq is None or r.agreement is farq) and (lafz is None or lafz in r.broken)
        ]
        shown, pages = _page_of(lines, safha)
        context = {
            "lines": shown,
            "total": len(lines),
            "kind": farq,
            "word": lafz,
            "scope": kitab,
            "number": safha,
            "pages": pages,
            "query": {k: v for k, v in request.query_params.items() if k != "safha"},
            "has_legacy": has_legacy,
            "ready": records is not None,
        }
        return templates.TemplateResponse(request, "compared.html", context)


def _add_golden(
    app: FastAPI,
    services: Services,
    lines: Sequence[GoldenLine],
    scored: GoldenReport,
    templates: Jinja2Templates,
) -> None:
    poets = tuple(dict.fromkeys(line.poet for line in lines))

    def page(request: Request, template: str, **context: Any) -> HTMLResponse:
        return templates.TemplateResponse(request, template, {"base": _GOLDEN, **context})

    def known(poet: str | None) -> None:
        if poet is not None and poet not in poets:
            raise _not_found()

    @app.get(_GOLDEN)
    def golden(request: Request, shair: str | None = None) -> HTMLResponse:
        known(shair)
        records = scored.records
        found = (
            None
            if records is None
            else summarise([r for r in records if shair is None or r.line.poet == shair])
        )
        corrupt = [x for x in lines if x.restored and shair in (None, x.poet)]
        return page(
            request, "golden.html", found=found, poet=shair, poets=poets, corrupt=corrupt
        )

    @app.get(_GOLDEN + "/misre")
    def golden_lines(
        request: Request,
        qism: Outcome | None = None,
        ghair: bool = False,  # every line that is not right
        bahr: str | None = None,
        mili: str | None = None,
        lafz: str | None = None,
        shair: str | None = None,
        safha: int = 1,
    ) -> HTMLResponse:
        known(shair)
        expected = _find_meter(services, bahr) if bahr else None
        given = _find_meter(services, mili) if mili else None
        chosen = [
            r
            for r in scored.records or []
            if (qism is None or r.outcome is qism)
            and not (ghair and r.outcome is Outcome.RIGHT)
            and (expected is None or expected == r.line.expected[0])
            and (given is None or given == r.current)
            and (lafz is None or lafz in r.broken)
            and (shair is None or r.line.poet == shair)
        ]
        shown, pages = _page_of(chosen, safha)
        titles = [
            labels.OUTCOMES[qism] if qism else "",
            expected.name_urdu if expected else "",
            f"«{lafz}» پر ٹوٹنے والے مصرعے" if lafz else "",
        ]
        return page(
            request,
            "golden_lines.html",
            heading="، ".join(t for t in titles if t) or "سب مصرعے",
            records=shown,
            total=len(chosen),
            ready=scored.records is not None,
            poet=shair,
            number=safha,
            pages=pages,
            query={k: v for k, v in request.query_params.items() if k != "safha"},
        )

    @app.get(_GOLDEN + "/{poet}/{number}")
    def golden_ghazal(request: Request, poet: str, number: str) -> HTMLResponse:
        ghazal = [x for x in lines if (x.poet, x.ghazal) == (poet, number)]
        if not ghazal:
            raise _not_found()
        texts = [x.text for x in ghazal]
        scanned = scan_poem(services, texts)
        rhyme = _rhyme(ghazal_qafiya(services.qafiya, texts, is_ghazal=True))
        return page(
            request,
            "golden_ghazal.html",
            title=labels.ghazal(poet, number),
            poet=poet,
            expected=list(dict.fromkeys(x.expected[0] for x in ghazal)),
            lines=poem_view(scanned, services.terms, rhyme),
            meter=scanned.meter,
            qafiya=rhyme,
            restored={x.number: x.restored for x in ghazal if x.restored},
        )
