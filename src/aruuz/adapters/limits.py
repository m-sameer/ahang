"""What input the adapters accept, checked before the engine sees it."""

from __future__ import annotations

from collections.abc import Iterable

from aruuz.core import ScanResult

MAX_LINE_CHARS = 300
MAX_LINES = 500

_MESSAGES = {
    "empty": "there is no text to scan",
    "no_words": "the text has no Urdu words to scan",
    "many_lines": "send one line here, or use the poem scan for several",
    "line_too_long": f"a line can have at most {MAX_LINE_CHARS} characters",
    "too_many_lines": f"a poem can have at most {MAX_LINES} lines",
}


class InputError(ValueError):
    """The user's text cannot be scanned; ``code`` says why."""

    def __init__(self, code: str) -> None:
        super().__init__(_MESSAGES[code])
        self.code = code


def poem_lines(text: str) -> list[str]:
    """The non-blank lines of ``text``."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines:
        raise InputError("empty")
    if len(lines) > MAX_LINES:
        raise InputError("too_many_lines")
    if any(len(line) > MAX_LINE_CHARS for line in lines):
        raise InputError("line_too_long")
    return lines


def single_line(text: str) -> str:
    lines = poem_lines(text)
    if len(lines) > 1:
        raise InputError("many_lines")
    return lines[0]


def require_words(results: Iterable[ScanResult]) -> None:
    if not any(result.line.words for result in results):
        raise InputError("no_words")
