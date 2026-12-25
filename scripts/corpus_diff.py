#!/usr/bin/env python3
"""What a change to the engine does to every line, not only to the ones it is for.

Take a snapshot before a change and compare after it:

    uv run python scripts/corpus_diff.py save .snapshots/before.jsonl
    uv run python scripts/corpus_diff.py compare .snapshots/before.jsonl
    uv run python scripts/corpus_diff.py compare .snapshots/before.jsonl --show 50

A snapshot holds, for each line of the nusakh corpus (data/corpus) and of the
Pritchett set, the meter it gets alone, the meter it gets with its poem, and the
weights of its words there.  Lines are matched by id and text, so a change of the
corpus itself shows as lines gone and lines new, never as a change of the engine.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import asdict, dataclass
from enum import StrEnum
from itertools import groupby
from pathlib import Path

from aruuz.adapters.bootstrap import Services, build_services
from aruuz.adapters.corpus import load_corpus
from aruuz.adapters.golden import load_golden

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA = PROJECT_ROOT / "data"
PRITCHETT = PROJECT_ROOT / "tests" / "golden" / "pritchett.jsonl"


@dataclass(frozen=True)
class Reading:
    """How the engine reads one line."""

    key: str  # source|poem|number
    text: str
    alone: str | None  # slug of the meter
    in_poem: str | None
    weights: str  # of the words, within the poem; "" without a meter
    expected: tuple[str, ...] = ()  # where the source gives the meter


class Change(StrEnum):
    """From the worst to the best, then those that need a look."""

    BROKEN = "right before, wrong now"
    LOST = "had a meter, has none"
    MENDED = "wrong before, right now"
    GAINED = "had no meter, has one"
    METER = "another meter with its poem"
    ALONE = "another meter alone"
    WEIGHTS = "same meter, other weights"


Poem = tuple[str, Sequence[str], Sequence[tuple[str, ...]]]  # key, lines, meters expected


def _poems(services: Services) -> Iterator[Poem]:
    for book in load_corpus(DATA / "corpus").books:
        for poem in book.poems:
            yield f"{book.slug}|{poem.id}", poem.lines, ((),) * len(poem.lines)
    golden = load_golden(PRITCHETT, services)
    for (poet, ghazal), group in groupby(golden, key=lambda x: (x.poet, x.ghazal)):
        lines = list(group)
        meters = [tuple(m.slug for m in x.expected) for x in lines]
        yield f"pritchett|{poet}|{ghazal}", [x.text for x in lines], meters


def read_poem(services: Services, poem: Poem) -> Iterator[Reading]:
    key, lines, expected = poem
    together = services.engine.scan_lines(lines, services.config)
    for number, (text, whole, meters) in enumerate(zip(lines, together, expected, strict=True), 1):
        alone, best = services.engine.scan(text, services.config).dominant, whole.dominant
        weights = " ".join("".join(map(str, w)) for w in best.word_weights) if best else ""
        yield Reading(
            f"{key}|{number}",
            text,
            alone.meter.slug if alone else None,
            best.meter.slug if best else None,
            weights,
            meters,
        )


def change(before: Reading, after: Reading) -> Change | None:
    if after.expected and (before.in_poem in after.expected) != (after.in_poem in after.expected):
        return Change.MENDED if after.in_poem in after.expected else Change.BROKEN
    if before.in_poem != after.in_poem:
        if after.in_poem is None:
            return Change.LOST
        return Change.GAINED if before.in_poem is None else Change.METER
    if before.alone != after.alone:
        return Change.ALONE
    return Change.WEIGHTS if before.weights != after.weights else None


def compare(
    before: Iterable[Reading], after: Iterable[Reading]
) -> tuple[dict[Change, list[tuple[Reading, Reading]]], int, int]:
    """The changed lines by kind, and how many lines are only before and only after."""
    old = {(r.key, r.text): r for r in before}
    found: dict[Change, list[tuple[Reading, Reading]]] = defaultdict(list)
    new = 0
    for now in after:
        was = old.pop((now.key, now.text), None)
        if was is None:
            new += 1
        elif (kind := change(was, now)) is not None:
            found[kind].append((was, now))
    return found, len(old), new


def save(path: Path, readings: Iterable[Reading]) -> int:
    path.parent.mkdir(parents=True, exist_ok=True)
    rows = [json.dumps(asdict(r), ensure_ascii=False) for r in readings]
    path.write_text("".join(f"{row}\n" for row in rows), encoding="utf-8")
    return len(rows)


def load(path: Path) -> Iterator[Reading]:
    with path.open(encoding="utf-8") as lines:
        for line in lines:
            row = json.loads(line)
            yield Reading(**{**row, "expected": tuple(row["expected"])})


def _show(kind: Change, was: Reading, now: Reading) -> str:
    if kind is Change.WEIGHTS:
        what = f"{was.weights}  ->  {now.weights}"
    elif kind is Change.ALONE:
        what = f"{was.alone}  ->  {now.alone}"
    else:
        what = f"{was.in_poem}  ->  {now.in_poem}"
    return f"  {now.key}\n    {now.text}\n    {what}"


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("action", choices=("save", "compare"))
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("--show", type=int, default=10, help="lines to print of each kind")
    args = parser.parse_args()
    if args.action == "compare" and not args.snapshot.is_file():
        print(f"error: no snapshot at {args.snapshot}", file=sys.stderr)
        return 1

    services = build_services(DATA)
    readings = [r for poem in _poems(services) for r in read_poem(services, poem)]
    if args.action == "save":
        print(f"{args.snapshot}: {save(args.snapshot, readings):,} lines")
        return 0

    found, gone, new = compare(load(args.snapshot), readings)
    books = Counter(r.key.split("|", 1)[0] for r in readings)
    print(", ".join(f"{name} {n:,} lines" for name, n in books.items()))
    if gone or new:
        print(f"the text changed: {gone} lines gone, {new} new; these are not compared")
    for kind in Change:
        rows = found.get(kind, [])
        print(f"{kind.value + ':':<30}{len(rows)}")
        for was, now in rows[: args.show]:
            print(_show(kind, was, now))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
