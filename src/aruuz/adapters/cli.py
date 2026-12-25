"""The ``ahang`` command."""

from __future__ import annotations

import json
import sys
from dataclasses import asdict
from importlib.util import find_spec
from pathlib import Path
from typing import Annotated, Any, NoReturn

import typer

from aruuz.core import (
    Break,
    Meter,
    MeterCandidate,
    NormalizedLine,
    ScanResult,
    weight_to_legacy_glyph,
)

from .bootstrap import Form, Review, Services, build_services, default_data_dir
from .limits import InputError, poem_lines, require_words, single_line
from .poems import review_text, scan_poem
from .rhymes import PoemQafiya, find_qafiya
from .serialize import (
    Terms,
    islah_to_dict,
    meter_to_dict,
    poem_to_dict,
    qafiya_to_dict,
    result_to_dict,
)

app = typer.Typer(
    help="Scan Urdu verse: = is a long syllable, - a short one.", add_completion=False
)
AsJson = Annotated[bool, typer.Option("--json", help="Print the full result as JSON.")]


def _need(module: str, extra: str) -> None:
    """The web app and the MCP server are extras of the package."""
    if find_spec(module) is None:
        _fail(f'this needs more packages: pip install "ahang[{extra}]"')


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


def _show_faults(line: NormalizedLine, near: MeterCandidate) -> None:
    for d in near.divergences:
        word = line.words[d.word_index].surface if d.word_index >= 0 else "start of line"
        typer.echo(f"    {word}: {d.note}")
    if len(near.breaks) > 1:
        places = "; ".join(_place(line, each) for each in near.breaks)
        typer.echo(f"    one change would mend it, at any of: {places}")


def _place(line: NormalizedLine, place: Break) -> str:
    words = [w.surface for w in line.words]
    if place.words:
        return " ".join(words[place.first : place.first + place.words])
    if place.first == len(words):
        return "a word missing at the end"
    return f"a word missing before {words[place.first]}"


def _show(result: ScanResult, terms: Terms) -> None:
    line = result.line
    typer.echo(line.raw)
    if result.dominant is None:
        typer.echo("  No meter fits this line.")
        for near in result.candidates:
            typer.echo(f"  near: {near.meter.name_urdu}  [{near.meter.slug}]")
            _show_faults(line, near)
        return
    best = result.dominant
    typer.echo(f"  {best.meter.name_urdu}  [{best.meter.slug}]")
    if result.is_ambiguous:
        names = ", ".join(f"{m.name_urdu} [{m.slug}]" for m in result.rivals)
        typer.echo(f"  ambiguous: fits as well {names}")
    if (gone := result.departure) is not None:
        typer.echo(f"  leaves the poem's {gone.meter.name_urdu}  [{gone.meter.slug}]")
        _show_faults(line, gone)
    _show_feet(best, terms)
    pairs = zip(line.words, best.word_weights, strict=True)
    typer.echo("  " + "  ".join(f"{word.surface} {_glyphs(w) or '.'}" for word, w in pairs))
    for used in best.licenses:
        typer.echo(f"  license: {used.kind.value} ({line.words[used.word_index].surface})")
    if (split := terms.split_word(best)) is not None:
        typer.echo(f"  shikast-e-narawa: {line.words[split].surface} runs over the middle")
    for other in result.candidates[1:]:
        if other.meter in result.rivals:
            continue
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


def _read(file: str) -> str:
    try:
        return sys.stdin.read() if file == "-" else Path(file).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as error:
        _fail(f"cannot read {file}: {error}")


@app.command()
def poem(
    ctx: typer.Context,
    file: Annotated[str, typer.Argument(help="A UTF-8 text file, or - for standard input.")],
    as_json: AsJson = False,
) -> None:
    """Scan a poem, one misra per line."""
    text = _read(file)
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
def qafiya(
    ctx: typer.Context,
    file: Annotated[str, typer.Argument(help="A UTF-8 text file, or - for standard input.")],
    form: Annotated[Form, typer.Option(help="Which lines rhyme.")] = Form.GHAZAL,
    as_json: AsJson = False,
) -> None:
    """Find the radif, qafiya, rawi and faults of a poem."""
    text = _read(file)
    services = _services(ctx)
    try:
        found = find_qafiya(services.qafiya, poem_lines(text), form)
    except InputError as error:
        _fail(str(error))
    if as_json:
        _print_json(qafiya_to_dict(found))
    else:
        _show_qafiya(found)


def _show_qafiya(found: PoemQafiya) -> None:
    if not found.groups:
        typer.echo("Too few lines for a qafiya.")
    for group in found.groups:
        result, numbers = group.result, [n + 1 for n in group.lines]
        typer.echo("Lines " + ", ".join(map(str, numbers)))
        if result.anatomy is None or result.kind is None:
            typer.echo(f"  No qafiya: {'; '.join(result.diagnostics)}")
            continue
        typer.echo(f"  radif: {result.anatomy.radif or '-'}")
        typer.echo("  qafiya: " + ", ".join(q or "?" for q in result.qafiyas))
        slots = asdict(result.anatomy)
        letters = "  ".join(f"{k} {v}" for k, v in slots.items() if v and k != "radif")
        typer.echo(f"  {result.kind.value}: {letters}")
        for fault in result.faults:
            pair = f"lines {numbers[fault.line_a]} and {numbers[fault.line_b]}"
            typer.echo(f"  fault: {fault.kind.value} ({fault.detail}), {pair}")
        for advice in result.diagnostics:
            typer.echo(f"  permitted: {advice}")
        for note in result.notes:
            typer.echo(f"  note: {note.kind.value} {note.detail}, line {numbers[note.line]}")


@app.command()
def islah(
    ctx: typer.Context,
    file: Annotated[str, typer.Argument(help="A UTF-8 text file, or - for standard input.")],
    meter: Annotated[
        str | None, typer.Option(help="Slug of the meter meant (default: the poem's own).")
    ] = None,
    as_json: AsJson = False,
) -> None:
    """Show where lines leave the meter, and small repairs that bring them back."""
    text = _read(file)
    services = _services(ctx)
    try:
        review = review_text(services, text, meter)
    except InputError as error:
        _fail(str(error))
    except KeyError:
        _fail(f"no meter is called {meter!r}; see `ahang meters`")
    if as_json:
        _print_json(islah_to_dict(review, services.terms))
    else:
        _show_islah(review, services.terms)


def _show_islah(review: Review, terms: Terms) -> None:
    if review.meter is None:
        typer.echo("No line is near a meter; name the one you mean with --meter.\n")
    else:
        which = "Nearest meter" if review.is_nearest else "Meter"
        typer.echo(f"{which}: {review.meter.name_urdu}  [{review.meter.slug}]\n")
        if not review.repairable:
            typer.echo("This meter accepts too much for repairs to mean anything.\n")
    for line in review.lines:
        if line.fits:
            typer.echo(f"{line.result.line.raw}\n  fits")
        else:
            _show(line.result, terms)
        for s in line.suggestions:
            typer.echo(f"  {s.kind.value}: {s.text}")
        typer.echo()


@app.command()
def mcp(
    ctx: typer.Context,
    http: Annotated[bool, typer.Option(help="Serve over HTTP instead of stdio.")] = False,
    port: int = 8001,
    host: Annotated[
        str,
        typer.Option(help="Address to bind for --http (default: 127.0.0.1, this computer only)."),
    ] = "127.0.0.1",
    public_host: Annotated[
        str | None,
        typer.Option(help="Public hostname to admit (with the local ones); for a "
                         "reverse-proxied deployment."),
    ] = None,
) -> None:
    """Serve the engines to AI assistants (MCP; default: this computer only)."""
    _need("fastmcp", "mcp")
    from .mcp import create_mcp, create_mcp_app

    server = create_mcp(_services(ctx))
    if http:
        import uvicorn

        uvicorn.run(create_mcp_app(server, public_host), host=host, port=port, log_level="warning")
    else:
        server.run("stdio", show_banner=False)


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
        _fail(f"no meter is called {slug!r}; see `ahang meters`")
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
    host: Annotated[
        str, typer.Option(help="Address to bind (default: 127.0.0.1, this computer only).")
    ] = "127.0.0.1",
    corpus_dir: Annotated[
        Path | None, typer.Option(help="Corpus folder (default: corpus/ in the data folder).")
    ] = None,
    golden_dir: Annotated[
        Path | None,
        typer.Option(help="Baseline and golden data folder (default: tests/golden here)."),
    ] = None,
    public_host: Annotated[
        str | None,
        typer.Option(help="Public hostname to admit (with the local ones); for a "
                         "reverse-proxied deployment."),
    ] = None,
) -> None:
    """Open the web app (default: this computer only)."""
    _need("fastapi", "web")
    import uvicorn

    from .corpus import load_corpus
    from .golden import load_golden
    from .legacy import check_verified, load_legacy
    from .qafiya_golden import load_qafiya_cases, score_qafiya
    from .web.app import create_app

    services = _services(ctx)
    try:
        corpus = load_corpus(corpus_dir or ctx.obj / "corpus", ctx.obj / "corruptions.yaml")
        golden = golden_dir or default_data_dir().parent / "tests" / "golden"
        legacy = load_legacy(golden / "baseline.jsonl", corpus)
        verified = check_verified(golden, services)
        cases = load_qafiya_cases(golden / "qafiya.jsonl", golden / "qafiya_baseline.jsonl")
        pritchett = load_golden(
            golden / "pritchett.jsonl",
            services,
            golden / "baseline.jsonl",
            golden / "pritchett_corruptions.yaml",
        )
    except (OSError, ValueError, KeyError) as error:
        _fail(f"cannot read the corpus or the golden data: {error!r}")
    typer.echo(f"http://{host}:{port}")
    rhymes = score_qafiya(services.qafiya_of_lines, cases) if cases else None
    allowed_hosts = ["127.0.0.1", "localhost"]
    if public_host is not None:
        allowed_hosts.append(public_host)
    web = create_app(services, corpus, legacy, verified, pritchett, rhymes, allowed_hosts)
    uvicorn.run(web, host=host, port=port, log_level="warning")


def main() -> None:
    app()
