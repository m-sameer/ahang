"""Which lines of a poem rhyme with each other."""

from __future__ import annotations

from enum import StrEnum


class Form(StrEnum):
    GHAZAL = "ghazal"  # also qasida, and qita, which has no matla
    MASNAVI = "masnavi"
    RUBAI = "rubai"


def rhyming_groups(count: int, form: Form, *, has_matla: bool) -> tuple[tuple[int, ...], ...]:
    if form is Form.MASNAVI:
        return tuple((i, i + 1) for i in range(0, count - 1, 2))
    if form is Form.RUBAI:
        return tuple(
            tuple(i + k for k in (0, 1, 3)) for i in range(0, count - 3, 4)
        )
    seconds = tuple(range(1, count, 2))
    group = (0, *seconds) if has_matla else seconds
    return (group,) if group else ()
