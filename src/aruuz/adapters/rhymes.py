"""The qafiya of a poem, for every adapter."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .bootstrap import Form, RhymeGroup


@dataclass(frozen=True)
class PoemQafiya:
    form: Form
    lines: tuple[str, ...]
    groups: tuple[RhymeGroup, ...]


def find_qafiya(
    engine: Callable[[Sequence[str], Form], tuple[RhymeGroup, ...]],
    lines: Sequence[str],
    form: Form,
) -> PoemQafiya:
    return PoemQafiya(form, tuple(lines), engine(lines, form))


_TELLING = 6  # lines that, without a radif, seldom keep one rhyme by chance


def ghazal_qafiya(
    engine: Callable[[Sequence[str], Form], tuple[RhymeGroup, ...]],
    lines: Sequence[str],
    is_ghazal: bool = False,
) -> PoemQafiya | None:
    """The qafiya of lines not said to be a ghazal, if they rhyme as one without fault.

    ``is_ghazal``: they are one, though perhaps not whole.
    """
    from .bootstrap import Form

    found = find_qafiya(engine, lines, Form.GHAZAL)
    if not found.groups:
        return None
    result = found.groups[0].result
    if result.anatomy is None or result.faults:
        return None
    telling = is_ghazal or bool(result.anatomy.radif) or len(lines) >= _TELLING
    return found if telling else None
