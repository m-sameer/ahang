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
