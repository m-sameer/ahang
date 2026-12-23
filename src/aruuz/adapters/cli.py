"""The ``aruuz`` command."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Annotated, Any, NoReturn

import typer

from aruuz.core import Meter, MeterCandidate, ScanResult, weight_to_legacy_glyph

from .bootstrap import Services, build_services, default_data_dir
from .limits import InputError, poem_lines, require_words, single_line
from .poems import scan_poem
from .serialize import Terms, meter_to_dict, poem_to_dict, result_to_dict

app = typer.Typer(
    help="Scan Urdu verse: = is a long syllable, - a short one.", add_completion=False
)
AsJson = Annotated[bool, typer.Option("--json", help="Print the full result as JSON.")]


def _fail(message: str) -> NoReturn:
    typer.echo(f"error: {message}", err=True)
    raise typer.Exit(2)


@app.callback()
def main_options(
    ctx: typer.Context,
    data_dir: Annotated[
        Path | None, typer.Option(help="Data folder (default: $ARUUZ_DATA_DIR or data/).")
    ] = None,
) -> None:
    ctx.obj = data_dir or default_data_dir()


def _services(ctx: typer.Context) -> Services:
    try:
        return build_services(ctx.obj)
    except (OSError, ValueError) as error:
        _fail(f"cannot load the data in {ctx.obj}: {error}")


def _print_json(data: Any) -> None:
    typer.echo(json.dumps(data, ensure_ascii=False, indent=2))


def _glyphs(weights: tuple[int, ...]) -> str:
    return "".join(map(weight_to_legacy_glyph, weights))


def _show_feet(candidate: MeterCandidate, terms: Terms) -> None:
    for name, weights in zip(candidate.feet_found, terms.feet_of(candidate), strict=True):
        typer.echo(f"    {_glyphs(weights):<6} {terms.rukn_names[name]}")


def _show(result: ScanResult, terms: Terms) -> None:
    line = result.line
    typer.echo(line.raw)
    if result.dominant is None:
        typer.echo("  No meter fits this line.")
        for near in result.candidates:
            typer.echo(f"  near: {near.meter.name_urdu}  [{near.meter.slug}]")
            for d in near.divergences:
                word = line.words[d.word_index].surface if d.word_index >= 0 else "start of line"
                typer.echo(f"    {word}: {d.note}")
        return
    best = result.dominant
    typer.echo(f"  {best.meter.name_urdu}  [{best.meter.slug}]")
    _show_feet(best, terms)
    pairs = zip(line.words, best.word_weights, strict=True)
    typer.echo("  " + "  ".join(f"{word.surface} {_glyphs(w) or '.'}" for word, w in pairs))
    for used in best.licenses:
        typer.echo(f"  license: {used.kind.value} ({line.words[used.word_index].surface})")
    for other in result.candidates[1:]:
        typer.echo(f"  also fits: {other.meter.name_urdu}  [{other.meter.slug}]")


@app.command()
def scan(ctx: typer.Context, line: str, as_json: AsJson = False) -> None:
    """Scan one line."""
    services = _services(ctx)
    try:
        result = services.engine.scan(single_line(line), services.config)
        require_words([result])
    except InputError as error:
        _fail(str(error))
    if as_json:
        _print_json(result_to_dict(result, services.terms))
    else:
        _show(result, services.terms)


@app.command()
def poem(
    ctx: typer.Context,
    file: Annotated[str, typer.Argument(help="A UTF-8 text file, or - for standard input.")],
    as_json: AsJson = False,
) -> None:
    """Scan a poem, one misra per line."""
    try:
        text = sys.stdin.read() if file == "-" else Path(file).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        _fail(f"cannot read {file}: {error}")
    services = _services(ctx)
    try:
        scanned = scan_poem(services, poem_lines(text))
        require_words(scanned.results)
    except InputError as error:
        _fail(str(error))
    if as_json:
        _print_json(
            poem_to_dict(scanned.results, scanned.meter, scanned.followed, services.terms)
        )
        return
    name = f"{scanned.meter.name_urdu}  [{scanned.meter.slug}]" if scanned.meter else "none"
    typer.echo(f"Poem meter: {name}\n")
    for result, followed in zip(scanned.results, scanned.followed, strict=True):
        if result.dominant is not None and not followed:
            typer.echo("! not in the poem's meter")
        _show(result, services.terms)
        typer.echo()


@app.command()
def meters(ctx: typer.Context, as_json: AsJson = False) -> None:
    """List every meter."""
    services = _services(ctx)
    found = services.registry.meters()
    if as_json:
        _print_json([meter_to_dict(m, services.terms) for m in found])
        return
    for m in found:
        typer.echo(f"{m.slug}  {m.name_urdu}  {_pattern(m, services.terms)}")


def _pattern(meter: Meter, terms: Terms) -> str:
    return "/".join(_glyphs(terms.rukn_weights[f]) for f in meter.feet)


@app.command()
def meter(ctx: typer.Context, slug: str, as_json: AsJson = False) -> None:
    """Show one meter with its derivation."""
    services = _services(ctx)
    try:
        found = services.registry.by_slug(slug)
    except KeyError:
        _fail(f"no meter is called {slug!r}; see `aruuz meters`")
    if as_json:
        _print_json(meter_to_dict(found, services.terms))
        return
    typer.echo(f"{found.name_urdu}\n{found.name_roman}")
    for name in found.feet:
        glyphs = _glyphs(services.terms.rukn_weights[name])
        typer.echo(f"    {glyphs:<6} {services.terms.rukn_names[name]}")
    for step in found.lineage:
        typer.echo(f"  {services.terms.zihaf_names[step.zihafat]}: {step.description}")


@app.command()
def serve(
    ctx: typer.Context,
    port: int = 8000,
    corpus_dir: Annotated[
        Path | None, typer.Option(help="Corpus folder (default: corpus/ in the data folder).")
    ] = None,
    golden_dir: Annotated[
        Path | None,
        typer.Option(help="Baseline and golden data folder (default: tests/golden here)."),
    ] = None,
) -> None:
    """Open the web app on this computer only (127.0.0.1)."""
    import uvicorn

    from .corpus import load_corpus
    from .golden import load_golden
    from .legacy import check_verified, load_legacy
    from .web.app import create_app

    services = _services(ctx)
    try:
        corpus = load_corpus(corpus_dir or ctx.obj / "corpus")
        golden = golden_dir or default_data_dir().parent / "tests" / "golden"
        legacy = load_legacy(golden / "baseline.jsonl", corpus)
        verified = check_verified(golden, services)
        pritchett = load_golden(golden / "pritchett.jsonl", services, golden / "baseline.jsonl")
    except (OSError, ValueError, KeyError) as error:
        _fail(f"cannot read the corpus or the golden data: {error!r}")
    typer.echo(f"http://127.0.0.1:{port}")
    web = create_app(services, corpus, legacy, verified, pritchett)
    uvicorn.run(web, host="127.0.0.1", port=port, log_level="warning")


def main() -> None:
    app()
