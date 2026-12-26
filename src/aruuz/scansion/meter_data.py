"""Schema and loader for the declarative meter YAML (``data/*.yaml``).

Everything is validated here, before compilation: unknown keys, duplicate
slugs, unknown arkan, and feet that their stated zihafat cannot produce.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Annotated, Any, Final, Literal

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from aruuz.core import WEIGHT_LONG, WEIGHT_SHORT, MeterCategory


class MeterDataError(ValueError):
    """The declarative data is malformed or inconsistent."""


Slug = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*$")]
Syllable = Literal["long", "short"]
Unit = Literal["sabab_khafif", "sabab_thaqil", "watad_majmu", "watad_mafruq"]

_SYLLABLE: Final[Mapping[str, int]] = {"long": WEIGHT_LONG, "short": WEIGHT_SHORT}
_UNITS: Final[Mapping[str, tuple[int, ...]]] = {
    "sabab_khafif": (WEIGHT_LONG,),
    "sabab_thaqil": (WEIGHT_SHORT, WEIGHT_SHORT),
    "watad_majmu": (WEIGHT_SHORT, WEIGHT_LONG),
    "watad_mafruq": (WEIGHT_LONG, WEIGHT_SHORT),
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Rukn(_Strict):
    slug: Slug
    urdu: str
    roman: str
    syllables: tuple[Syllable, ...] = Field(min_length=1)
    usul: tuple[Unit, ...] = ()

    @property
    def weights(self) -> tuple[int, ...]:
        return tuple(_SYLLABLE[s] for s in self.syllables)


class Zihaf(_Strict):
    slug: Slug
    urdu: str
    description: str
    effects: dict[Slug, Slug]
    base: Slug | None = None  # applies only to feet derived from this rukn


class Bahr(_Strict):
    slug: Slug
    urdu: str
    cycle: tuple[Slug, ...] = Field(min_length=1)


class Foot(_Strict):
    """One foot of a misra; ``via`` lists the zihafat applied to the base rukn."""

    rukn: Slug
    via: tuple[Slug, ...] = ()


class LegacyRef(_Strict):
    id: int
    name_urdu: str
    split: bool = False  # refers to the mora-split realization of these feet


class MoraEquivalence(_Strict):
    """Which long of which feet may be realized as two shorts."""

    feet: Literal["all"] | tuple[int, ...]  # 1-based foot numbers
    split: Literal["first_long", "second_long"]
    renamed_as: tuple[Slug, ...]  # arkan that name the split feet, in order of preference
    # A rukn of as many beats that may stand for a foot, but only in a line whose
    # meter is known from its poem.
    rarely: Slug | None = None


class _Feet(_Strict):
    feet: tuple[Foot, ...] = Field(min_length=1)
    legacy: tuple[LegacyRef, ...] = ()

    @field_validator("feet", mode="before")
    @classmethod
    def _bare_rukn(cls, value: Any) -> Any:
        if isinstance(value, list):
            return [{"rukn": f} if isinstance(f, str) else f for f in value]
        return value


class Variant(_Feet):
    """An alternative foot sequence of the same meter.

    ``taskin_across: [n]`` derives feet n and n+1 from the main sequence by
    taskin-e-awsat over the foot boundary: the short that ends foot n and the
    short that opens foot n+1 become one long, which stays in foot n.
    """

    taskin_across: tuple[int, ...] = ()


class MeterDecl(_Feet):
    slug: Slug
    name_urdu: str
    name_roman: str
    category: MeterCategory
    bahr: Slug
    usage: Literal[0, 1] = 1
    canonical: bool = False  # whole poems are written in it; settles a tie for a poem
    only_for_poems: bool = False  # fits too much to be found in a line alone
    shatr_after: int | None = None
    mora_equivalence: MoraEquivalence | None = None
    variants: tuple[Variant, ...] = ()


class _ArkanFile(_Strict):
    arkan: tuple[Rukn, ...]


class _ZihafatFile(_Strict):
    zihafat: tuple[Zihaf, ...]


class _BuhurFile(_Strict):
    buhur: tuple[Bahr, ...]
    meters: tuple[MeterDecl, ...]


@dataclass(frozen=True)
class MeterData:
    """Validated declarations, keyed by slug, in file order."""

    arkan: Mapping[str, Rukn]
    zihafat: Mapping[str, Zihaf]
    buhur: Mapping[str, Bahr]
    meters: tuple[MeterDecl, ...]


def load_yaml[File: BaseModel](path: Path, schema: type[File]) -> File:
    """Parse and validate one YAML file."""
    try:
        return schema.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
    except (OSError, yaml.YAMLError, ValidationError) as exc:
        raise MeterDataError(f"{path.name}: {exc}") from exc


def _by_slug[Item: (Rukn, Zihaf, Bahr)](
    items: tuple[Item, ...], what: str
) -> dict[str, Item]:
    found: dict[str, Item] = {}
    for item in items:
        if item.slug in found:
            raise MeterDataError(f"duplicate slug in {what}: {item.slug}")
        found[item.slug] = item
    return found


def load_meter_data(data_dir: Path) -> MeterData:
    """Load and cross-check arkan, zihafat and buhur."""
    arkan = _by_slug(load_yaml(data_dir / "arkan.yaml", _ArkanFile).arkan, "arkan")
    zihafat = _by_slug(load_yaml(data_dir / "zihafat.yaml", _ZihafatFile).zihafat, "zihafat")
    file = load_yaml(data_dir / "buhur.yaml", _BuhurFile)
    data = MeterData(arkan, zihafat, _by_slug(file.buhur, "buhur"), file.meters)

    for rukn in arkan.values():
        if rukn.usul and rukn.weights != tuple(w for u in rukn.usul for w in _UNITS[u]):
            raise MeterDataError(f"rukn {rukn.slug}: usul does not add up to its syllables")
    for zihaf in zihafat.values():
        for name in (*zihaf.effects, *zihaf.effects.values()):
            _known(arkan, name, f"zihaf {zihaf.slug}")
    for bahr in data.buhur.values():
        for name in bahr.cycle:
            _known(arkan, name, f"bahr {bahr.slug}")

    slugs: set[str] = set()
    for meter in data.meters:
        if meter.slug in slugs:
            raise MeterDataError(f"duplicate slug in meters: {meter.slug}")
        slugs.add(meter.slug)
        _check_meter(data, meter)
    return data


def _known(table: Mapping[str, object], name: str, where: str) -> None:
    if name not in table:
        raise MeterDataError(f"{where}: unknown reference {name!r}")


def _check_meter(data: MeterData, meter: MeterDecl) -> None:
    where = f"meter {meter.slug}"
    _known(data.buhur, meter.bahr, where)
    if meter.canonical and meter.category is not MeterCategory.REGULAR:
        raise MeterDataError(f"{where}: only a regular meter can be canonical")
    if meter.shatr_after is not None and not 0 < meter.shatr_after < len(meter.feet):
        raise MeterDataError(f"{where}: shatr_after out of range")
    if (
        meter.mora_equivalence is not None
        and meter.mora_equivalence.feet != "all"
        and not all(1 <= n <= len(meter.feet) for n in meter.mora_equivalence.feet)
    ):
        raise MeterDataError(f"{where}: mora_equivalence names a missing foot")

    if meter.mora_equivalence is not None:
        for name in meter.mora_equivalence.renamed_as:
            _known(data.arkan, name, where)
        if (rare := meter.mora_equivalence.rarely) is not None:
            _known(data.arkan, rare, where)
            beats = sum(data.arkan[rare].weights)
            if all(sum(data.arkan[f.rukn].weights) != beats for f in meter.feet[:-1]):
                raise MeterDataError(f"{where}: no foot has the beats of {rare}")

    cycle = data.buhur[meter.bahr].cycle
    # The hindi meters count morae; their feet only name the result.
    derives = meter.category is not MeterCategory.HINDI
    parts = [(meter.feet, frozenset[int]())]
    parts += [(v.feet, _check_taskin_across(data, meter, v, where)) for v in meter.variants]
    for feet, already_derived in parts:
        for i, foot in enumerate(feet):
            _known(data.arkan, foot.rukn, where)
            if not derives or i in already_derived:
                continue
            # The cycle begins anew after a break: each half of a doubled
            # musaddas (khafif) opens with the first foot of its bahr.
            in_half = i % meter.shatr_after if meter.shatr_after else i
            current = base = cycle[in_half % len(cycle)]
            for name in foot.via:
                _known(data.zihafat, name, where)
                effects = data.zihafat[name].effects
                if current not in effects or data.zihafat[name].base not in (None, base):
                    raise MeterDataError(f"{where}: {name} does not apply to {current}")
                current = effects[current]
            if current != foot.rukn:
                raise MeterDataError(
                    f"{where}: foot {i + 1} is {foot.rukn}, but zihafat {list(foot.via)} "
                    f"turn {base} into {current}"
                )


def _check_taskin_across(
    data: MeterData, meter: MeterDecl, variant: Variant, where: str
) -> frozenset[int]:
    """Indices of the feet that ``taskin_across`` accounts for."""
    derived: set[int] = set()
    for number in variant.taskin_across:
        pair = slice(number - 1, number + 1)
        for foot in (*meter.feet[pair], *variant.feet[pair]):
            _known(data.arkan, foot.rukn, where)
        main = [data.arkan[f.rukn].weights for f in meter.feet[pair]]
        ours = [data.arkan[f.rukn].weights for f in variant.feet[pair]]
        if (
            len(main) != 2
            or main[0][-1] != WEIGHT_SHORT
            or main[1][0] != WEIGHT_SHORT
            or ours != [(*main[0][:-1], WEIGHT_LONG), main[1][1:]]
        ):
            raise MeterDataError(f"{where}: taskin_across {number} does not give these feet")
        derived |= {number - 1, number}
    return frozenset(derived)
