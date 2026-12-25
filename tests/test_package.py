"""The installed package: its short way in, and the data it carries."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

import pytest

import ahang

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def engine() -> ahang.Ahang:
    return ahang.load()


def test_the_package_carries_every_data_file() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    listed = project["tool"]["hatch"]["build"]["targets"]["wheel"]["force-include"]
    files = {f"data/{p.name}" for p in (ROOT / "data").iterdir() if p.suffix in (".yaml", ".db")}
    assert set(listed) == files
    assert all(target == f"aruuz/{source}" for source, target in listed.items())


def test_every_version_is_the_same() -> None:
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))["project"]
    server = json.loads((ROOT / "server.json").read_text(encoding="utf-8"))
    assert project["version"] == server["version"] == ahang.__version__
    assert len(server["description"]) <= 100  # the registry's limit


def test_the_short_way_in(engine: ahang.Ahang) -> None:
    lines = ["نقش فریادی ہے کس کی شوخیٔ تحریر کا", "کاغذی ہے پیرہن ہر پیکرِ تصویر کا"]
    best = engine.scan(lines[0]).dominant
    assert best is not None and best.meter.slug == "ramal_musamman_mahzuf"
    assert engine.poem(lines).followed == (True, True)
    assert engine.qafiya(lines).groups[0].result.qafiyas == ("تحریر", "تصویر")
    assert engine.islah(lines).meter == best.meter
    assert best.meter in engine.meters()
