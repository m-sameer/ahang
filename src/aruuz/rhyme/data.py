"""``data/qafiya.yaml``."""

from __future__ import annotations

from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field

from aruuz.scansion.meter_data import load_yaml


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ItaSuffixes(_Strict):
    suffix: tuple[str, ...]
    plural: tuple[str, ...]
    # against what the dictionary says of its own words in ان
    listed_plurals: frozenset[str] = frozenset()
    not_plural: frozenset[str] = frozenset()


class QafiyaData(_Strict):
    radif_share: float = Field(gt=0.5, le=1)
    rhyming_stems: float = Field(gt=0, le=1)
    known_stems: float = Field(ge=0, le=1)
    same_sound: dict[str, tuple[str, ...]]
    near_sound: tuple[tuple[str, ...], ...]
    endings: tuple[str, ...]
    ita: ItaSuffixes
    marks: dict[str, tuple[str, ...]]

    def sound_of(self, letter: str) -> str:
        return next((s for s, others in self.same_sound.items() if letter in others), letter)

    def are_near(self, a: str, b: str) -> bool:
        """Whether one of these as rawi for the other is ikfa, and not simply no rhyme."""
        a, b = self.sound_of(a), self.sound_of(b)
        return any(a in letters and b in letters for letters in self.near_sound)


def load_qafiya_data(data_dir: Path) -> QafiyaData:
    return load_yaml(data_dir / "qafiya.yaml", QafiyaData)
