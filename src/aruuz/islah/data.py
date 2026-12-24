"""``data/islah.yaml``."""

from __future__ import annotations

from collections.abc import Mapping
from functools import cached_property
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from aruuz.scansion.corrections import Status
from aruuz.scansion.meter_data import load_yaml


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Pair(_Strict):
    forms: tuple[str, str]
    status: Status


class IslahData(_Strict):
    most: int = Field(ge=1)
    longest: int = Field(ge=2)
    pairs: tuple[Pair, ...]
    spare: frozenset[str]
    izafat_languages: frozenset[str]
    izafat_words: frozenset[str]  # whatever the dictionary says of them
    lean_back: frozenset[str]
    lean_forward: frozenset[str]

    @cached_property
    def other_forms(self) -> Mapping[str, tuple[str, ...]]:
        """By word, the forms that may stand for it; reviewed pairs only."""
        found: dict[str, tuple[str, ...]] = {}
        for pair in self.pairs:
            if pair.status is Status.APPROVED:
                for form, other in (pair.forms, pair.forms[::-1]):
                    found[form] = (*found.get(form, ()), other)
        return found


def load_islah_data(data_dir: Path) -> IslahData:
    return load_yaml(data_dir / "islah.yaml", IslahData)
