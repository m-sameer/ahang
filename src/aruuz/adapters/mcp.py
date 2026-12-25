"""MCP server: the engines as tools, in this process."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from starlette.applications import Starlette

from .bootstrap import Form, Services
from .limits import InputError, poem_lines, require_words, single_line
from .poems import review_text
from .poems import scan_poem as scan_lines
from .rhymes import find_qafiya
from .serialize import islah_to_dict, meter_to_dict, poem_to_dict, qafiya_to_dict, result_to_dict

_INSTRUCTIONS = (
    "Scansion (aruz) and rhyme (qafiya) of Urdu verse in Urdu script. "
    "Weights: 1 short, 2 long, 0 either. Spans are character offsets into the line as sent. "
    "Send the poet's text unchanged, one misra per line."
)


def create_mcp(services: Services) -> FastMCP:
    server: FastMCP = FastMCP("ahang", instructions=_INSTRUCTIONS, mask_error_details=True)
    terms = services.terms

    @server.tool
    def scan_line(line: str) -> dict[str, Any]:
        """Scan one misra: its bahr, feet, weights, licenses and other meters that
        fit.  If it is ambiguous, "rivals" are the meters that
        fit as well.  If none fits, the nearest meters and where the line leaves them:
        "breaks" are all the places where one change would mend it."""

        def answer() -> dict[str, Any]:
            result = services.engine.scan(single_line(line), services.config)
            require_words([result])
            return result_to_dict(result, terms)

        return _checked(answer)

    @server.tool
    def scan_poem(text: str) -> dict[str, Any]:
        """Scan a poem, one misra per line: its bahr, and every line as in scan_line
        with whether it follows that bahr.  A line that fits no meter is held against
        the poem's own first; one that fits another meter has in "departure" where it
        leaves the poem's."""

        def answer() -> dict[str, Any]:
            scanned = scan_lines(services, poem_lines(text))
            require_words(scanned.results)
            return poem_to_dict(scanned.results, scanned.meter, scanned.followed, terms)

        return _checked(answer)

    @server.tool
    def qafiya_check(text: str, form: Form = Form.GHAZAL) -> dict[str, Any]:
        """Find the radif, qafiya words, harf-e-rawi and the other letters of the
        qafiya, whether it is muqayyad or mutlaq, and its faults and notes.  Use
        form "ghazal" for ghazal, qasida and qita, else "masnavi" or "rubai"."""
        return _checked(
            lambda: qafiya_to_dict(find_qafiya(services.qafiya, poem_lines(text), form))
        )

    @server.tool
    def islah(text: str, meter: str | None = None) -> dict[str, Any]:
        """Hold a poet's draft, one misra per line, against its own bahr or the one
        named by slug.  For each line that leaves it: where, and small repairs that
        bring it back (another form of a word, an izafat, a small word dropped).
        Repairs are checked for meter only, never for sense."""

        def answer() -> dict[str, Any]:
            try:
                return islah_to_dict(review_text(services, text, meter), terms)
            except KeyError:
                raise ToolError(f"no meter is called {meter!r}; see meters_list") from None

        return _checked(answer)

    @server.tool
    def meters_list() -> list[dict[str, str]]:
        """Every meter by slug, with its Urdu and Roman name."""
        return [
            {"slug": m.slug, "name_urdu": m.name_urdu, "name_roman": m.name_roman}
            for m in services.registry.meters()
        ]

    @server.tool
    def meter(slug: str) -> dict[str, Any]:
        """One meter with its feet and how zihafat derive it."""
        try:
            return meter_to_dict(services.registry.by_slug(slug), terms)
        except KeyError:
            raise ToolError(f"no meter is called {slug!r}; see meters_list") from None

    return server


def create_mcp_app(server: FastMCP, public_host: str | None = None) -> Starlette:
    """``server`` over HTTP, at ``/mcp``.  Only this computer and ``public_host`` are
    admitted as Host, and no pages of other sites.  Without sessions, since no tool
    remembers anything between calls."""
    return server.http_app(
        stateless_http=True,
        json_response=True,
        host_origin_protection=True,
        allowed_hosts=[public_host] if public_host is not None else None,
    )


def _checked(answer: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    try:
        return answer()
    except InputError as error:
        raise ToolError(str(error)) from None
