#!/usr/bin/env python3
"""Build ``tests/golden/qafiya.jsonl`` from the locked Pritchett set.

The result is locked too: a run that changes it needs the user's sign-off.

One object per ghazal: its rhyming lines, the radif, the qafiya word of each
line and, where the transliteration shows one, the short vowel before the last
letter of that word.  Radif and vowel come from Pritchett's transliteration in
``note``, not from the v2 engine, so the engine can be tested against them.

Only ghazals are kept in which transliteration and Urdu text agree on the
radif; the script says how many it left out.

Usage:
    uv run python scripts/build_qafiya_set.py
"""

from __future__ import annotations

import json
import re
from itertools import groupby
from pathlib import Path
from typing import Any

GOLDEN = Path(__file__).resolve().parent.parent / "tests" / "golden"
MARKS = {"a": "\u064e", "i": "\u0650", "u": "\u064f"}
_LAST_SYLLABLE = re.compile(r"(aa|ii|uu|ai|au|[aiueo])((?:[;:.])?[b-df-hj-np-tv-zA-Z]h?)$")
_RHYME = re.compile(r"(?:aa|ii|uu|ai|au|[aiueo])[^aiueo]*$")
_IZAFAT = "\u0650\u0654"


def spoken(row: dict[str, Any]) -> list[str]:
    text = row["note"].split("translit: ")[1].split("; https")[0]
    text = re.sub(r"-o-", " o ", re.sub(r"[!?,\"]|\.(?=\s|$)", "", text))
    return re.sub(r"-(?!e\b)", " ", text).split()


def shared_tail(lines: list[list[str]]) -> int:
    """How many words all lines end in, leaving each at least one more."""
    size = 0
    while all(len(x) > size + 1 for x in lines) and len({x[-1 - size] for x in lines}) == 1:
        size += 1
    return size


def vowel(word: str) -> str:
    found = _LAST_SYLLABLE.search(word)
    return MARKS.get(found[1], "") if found else ""


def rhyme(word: str) -> str:
    found = _RHYME.search(word)
    return found[0] if found else word


def ghazal(key: str, rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    place = [r["key"].rsplit(".", 2)[1:] for r in rows]
    seconds = [r for r, (_, line) in zip(rows, place, strict=True) if line == "2"]
    if len(seconds) < 2:
        return None
    size = shared_tail([spoken(r) for r in seconds])
    first = rows[0] if place[0] == ["01", "1"] else None
    tail = spoken(seconds[0])[-size:] if size else []
    if not size and len({rhyme(spoken(r)[-1]) for r in seconds}) > 1:
        return None  # no radif, and no plain rhyme to show that there is none
    has_matla = first is not None and (
        spoken(first)[-size:] == tail
        if size
        else rhyme(spoken(first)[-1]) == rhyme(spoken(seconds[0])[-1])
    )
    lines = [first, *seconds] if has_matla and first is not None else seconds
    if len(lines) < 3:
        return None
    written = [r["raw"].split() for r in lines]
    if shared_tail([[word.rstrip(_IZAFAT) for word in line] for line in written]) != size:
        return None
    qafiyas = [w[-1 - size] for w in written]
    if 2 * max(map(qafiyas.count, qafiyas)) > len(qafiyas):
        return None  # part of the radif, which one line then lacks
    return {
        "key": key,
        "has_matla": has_matla,
        "lines": [r["raw"] for r in lines],
        "radif": " ".join(written[0][-size:]) if size else "",
        "qafiyas": qafiyas,
        "vowels": [vowel(spoken(r)[-1 - size]) for r in lines],
        "status": "sourced",
    }


def main() -> None:
    with (GOLDEN / "pritchett.jsonl").open(encoding="utf-8") as file:
        rows = [json.loads(line) for line in file]
    groups = [
        (key, list(part)) for key, part in groupby(rows, key=lambda r: r["key"].split(".")[0])
    ]
    found = [g for key, part in groups if (g := ghazal(key, part)) is not None]
    with (GOLDEN / "qafiya.jsonl").open("w", encoding="utf-8") as file:
        for each in found:
            file.write(json.dumps(each, ensure_ascii=False) + "\n")
    print(f"{len(found)} ghazals written, {len(groups) - len(found)} left out")


if __name__ == "__main__":
    main()
