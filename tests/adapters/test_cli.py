"""The ``aruuz`` command."""

from __future__ import annotations

import json
from pathlib import Path

from typer.testing import CliRunner

from aruuz.adapters.cli import app

from .conftest import AAH, AMBIGUOUS, INSERTED, KAUN, NEAR_MISS, RAMAL_POEM, STRAY

SLUG = "ramal_musamman_makhbun_mahzuf"
run = CliRunner()


def test_scan_prints_the_meter_and_feet() -> None:
    result = run.invoke(app, ["scan", AAH])
    assert result.exit_code == 0
    assert "رمل مثمن مخبون محذوف" in result.output
    assert "فاعلاتن" in result.output
    assert "=-==" in result.output


def test_scan_json_is_the_shared_shape() -> None:
    result = run.invoke(app, ["scan", "--json", AAH])
    assert json.loads(result.output)["candidates"][0]["meter"]["slug"] == SLUG


def test_scan_without_a_match_shows_the_nearest() -> None:
    result = run.invoke(app, ["scan", NEAR_MISS])
    assert result.exit_code == 0
    assert "No meter" in result.output


def test_poem_reads_a_file_or_stdin(tmp_path: Path) -> None:
    path = tmp_path / "ghazal.txt"
    path.write_text(f"{AAH}\n\n{KAUN}\n", encoding="utf-8")
    for args, stdin in ((["poem", "--json", str(path)], None), (["poem", "--json", "-"], AAH)):
        result = run.invoke(app, args, input=stdin)
        assert result.exit_code == 0
        assert json.loads(result.output)["meter"]["slug"] == SLUG


def test_meters_and_meter() -> None:
    listing = run.invoke(app, ["meters"])
    assert SLUG in listing.output
    one = run.invoke(app, ["meter", SLUG])
    assert "خبن" in one.output


def test_mistakes_get_a_message_not_a_traceback(tmp_path: Path) -> None:
    for args in (
        ["meter", "no_such_meter"],
        ["poem", str(tmp_path / "missing.txt")],
        ["scan", ""],
        ["--data-dir", str(tmp_path), "scan", AAH],
    ):
        result = run.invoke(app, args)
        assert result.exit_code != 0, args
        assert "Traceback" not in result.output
        assert result.exception is None or isinstance(result.exception, SystemExit), args


def test_scan_says_when_a_line_is_ambiguous() -> None:
    assert "ambiguous: fits as well" in run.invoke(app, ["scan", AMBIGUOUS]).output
    assert "ambiguous" not in run.invoke(app, ["scan", NEAR_MISS]).output


def test_poem_says_where_lines_break() -> None:
    text = "\n".join([*RAMAL_POEM, INSERTED, STRAY])
    output = run.invoke(app, ["poem", "-"], input=text).output
    assert "one change would mend it, at any of" in output
    assert "leaves the poem's" in output
