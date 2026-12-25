"""How the engine takes lines that are wrong, and lines that are only spelled differently.

The golden sets ask whether good lines find their meter; an engine that let every
line pass would do well there.  Here good lines of the Pritchett set are damaged by
script, and the engine should refuse them.

A damaged line counts only if the damage is proven to break the meter: with every
word at the weights it has in the poet's own line, no form of the meter is left,
even if any final vowel may be long or short.  A line that is accepted all the same
was therefore saved by reading some other word differently.  The proof uses the
meters and the poet's line, but none of the licenses or other readings under test.
"""

from __future__ import annotations

import random
import unicodedata
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Final

from aruuz.adapters.bootstrap import Services
from aruuz.adapters.golden import GoldenLine, load_golden
from aruuz.core import WEIGHT_FLEX, WEIGHT_LONG, WEIGHT_SHORT, Meter, MeterCategory, ScanResult
from aruuz.scansion.compose import ScansionStack
from aruuz.scansion.letters import DIACRITICS, VOWELS_AND_HE, strip_marks, strip_weightless
from aruuz.scansion.matcher import FREE_COUNT, Target
from aruuz.scansion.registry import TrieNode

Weights = tuple[int, ...]
S, L = WEIGHT_SHORT, WEIGHT_LONG

SEED: Final = 7
# Words to put in, with weights that nobody disputes and no final vowel.
_FILLERS: Final[Mapping[str, Weights]] = {"بہت": (S, L), "آج": (L, S), "پھر": (L,), "دل": (L,)}


@dataclass(frozen=True)
class GoodLine:
    """A line that scans in the meter its source gives it."""

    words: tuple[str, ...]
    weights: tuple[Weights, ...]  # one for each word
    meter: Meter


@dataclass(frozen=True)
class Damaged:
    words: tuple[str, ...]
    weights: tuple[Weights, ...]
    places: frozenset[int]  # words of the damaged line at which it may be blamed


def good_line(services: Services, line: GoldenLine) -> GoodLine | None:
    """``None`` if the line does not fit, or its words cannot be told apart by spaces."""
    meter = line.expected[0]
    review = services.islah([line.text], meter.slug, False).lines[0]
    best, words = review.result.dominant, tuple(line.text.split())
    if not review.fits or best is None or len(review.result.line.words) != len(words):
        return None
    return GoodLine(words, best.word_weights, meter) if len(words) > 4 else None


# --- damage -------------------------------------------------------------------


def _drop(line: GoodLine, pick: random.Random) -> Damaged:
    i = pick.randrange(1, len(line.words) - 1)
    return Damaged(
        line.words[:i] + line.words[i + 1 :],
        line.weights[:i] + line.weights[i + 1 :],
        frozenset({i - 1, i}),
    )


def _repeat(line: GoodLine, pick: random.Random) -> Damaged:
    i = pick.randrange(len(line.words) - 1)
    return Damaged(
        line.words[: i + 1] + line.words[i:],
        line.weights[: i + 1] + line.weights[i:],
        frozenset({i, i + 1}),
    )


def _insert(line: GoodLine, pick: random.Random) -> Damaged:
    i, word = pick.randrange(1, len(line.words)), pick.choice(sorted(_FILLERS))
    return Damaged(
        (*line.words[:i], word, *line.words[i:]),
        (*line.weights[:i], _FILLERS[word], *line.weights[i:]),
        frozenset({i}),
    )


def _swap(line: GoodLine, pick: random.Random) -> Damaged:
    i = pick.randrange(len(line.words) - 1)

    def swapped[T](items: tuple[T, ...]) -> tuple[T, ...]:
        return (*items[:i], items[i + 1], items[i], *items[i + 2 :])

    return Damaged(swapped(line.words), swapped(line.weights), frozenset({i, i + 1}))


DAMAGE: Final[Mapping[str, Callable[[GoodLine, random.Random], Damaged]]] = {
    "word dropped": _drop,
    "word repeated": _repeat,
    "word inserted": _insert,
    "words swapped": _swap,
}


def _loosened(word: str, weights: Weights, *, last: bool) -> Weights:
    """The weights with a final vowel, and the end of the line, free."""
    bare = strip_weightless(strip_marks(word))  # میں ends in its vowel
    is_free = last or word[-1:] in DIACRITICS or bare[-1:] in VOWELS_AND_HE
    return (*weights[:-1], WEIGHT_FLEX) if weights and is_free else weights


def is_broken(line: Damaged, target: Target) -> bool:
    """Whether no form of the target fits the words at the weights they came with."""
    end = max((i for i, w in enumerate(line.weights) if w), default=-1)
    wanted = [
        weight
        for i, (word, weights) in enumerate(zip(line.words, line.weights, strict=True))
        for weight in _loosened(word, weights, last=i == end)
    ]
    nodes: list[TrieNode] = [target.whole]
    for weight in wanted:
        choices = (L, S) if weight == WEIGHT_FLEX else (weight,)
        nodes = [n.children[w] for n in nodes for w in choices if w in n.children]
    return not any(node.endings for node in nodes)


# --- measures -----------------------------------------------------------------


def _is_classical(meter: Meter) -> bool:
    return meter.category not in FREE_COUNT


def _blamed(result: ScanResult) -> set[int]:
    if not result.candidates:
        return set()
    return {d.word_index for d in result.candidates[0].divergences}


def _ratio(ok: int, total: int) -> dict[str, Any]:
    return {"ok": ok, "total": total, "pct": round(100 * ok / total, 1) if total else 0.0}


def measure_damage(
    services: Services, stack: ScansionStack, lines: Sequence[GoodLine], seed: int = SEED
) -> dict[str, Any]:
    """For each kind of damage: lines the poem's meter still takes, lines that find
    some classical meter when read alone, and refused lines blamed on the right word."""
    pick = random.Random(seed)
    counts = {kind: Counter[str]() for kind in DAMAGE}
    targets: dict[str, Target] = {}
    for line in lines:
        slug = line.meter.slug
        target = targets.setdefault(slug, stack.matcher.target([slug]))
        for kind, damage in DAMAGE.items():
            damaged, count = damage(line, pick), counts[kind]
            if not is_broken(damaged, target):
                count["harmless"] += 1
                continue
            count["broken"] += 1
            text = " ".join(damaged.words)
            alone = services.engine.scan(text, services.config).dominant
            count["alone"] += alone is not None and _is_classical(alone.meter)
            review = services.islah([text], slug, False).lines[0]
            if review.fits:
                count["accepted"] += 1
                count["izafat"] += bool(review.unwritten)
                continue
            blamed = _blamed(review.result)
            count["blamed"] += not damaged.places.isdisjoint(blamed)
            count["only"] += bool(blamed) and blamed <= damaged.places
    return {
        kind: {
            "harmless": n["harmless"],
            "accepted": _ratio(n["accepted"], n["broken"]),
            "accepted_by_unwritten_izafat": n["izafat"],
            "another_meter_alone": _ratio(n["alone"], n["broken"]),
            "blame_right": _ratio(n["blamed"], n["broken"] - n["accepted"]),
            # Blaming every word would always be right: here no sound word is blamed.
            "blame_only_right": _ratio(n["only"], n["broken"] - n["accepted"]),
        }
        for kind, n in counts.items()
    }


# The same line as other keyboards and editors write it.  None changes a sound.
SPELLINGS: Final[Mapping[str, Callable[[str], str]]] = {
    "arabic yeh": lambda text: text.replace("ی", "ي"),
    "arabic kaf": lambda text: text.replace("ک", "ك"),
    "arabic heh": lambda text: text.replace("ہ", "ه"),
    "decomposed": lambda text: unicodedata.normalize("NFD", text),
}


def _slug(services: Services, text: str) -> str | None:
    best = services.engine.scan(text, services.config).dominant
    return best.meter.slug if best else None


def measure_spellings(services: Services, texts: Sequence[str]) -> dict[str, Any]:
    """Of the lines that a spelling changes and that have a meter, those that keep it."""
    report: dict[str, Any] = {}
    for name, spell in SPELLINGS.items():
        kept = total = 0
        for text in texts:
            other = spell(text)
            if other == text or (meter := _slug(services, text)) is None:
                continue
            total += 1
            kept += _slug(services, other) == meter
        report[name] = _ratio(kept, total)
    return report


def measure_ambiguity(services: Services, texts: Sequence[str]) -> dict[str, Any]:
    """How many classical meters fit a good line that is read alone."""
    config = replace(services.config, top_k=len(services.registry.meters()))
    fits = Counter(
        sum(
            not c.divergences and _is_classical(c.meter)
            for c in services.engine.scan(text, config).candidates
        )
        for text in texts
    )
    total = sum(fits.values())
    return {
        "one_meter": _ratio(fits[1], total),
        "several": _ratio(sum(n for k, n in fits.items() if k > 1), total),
        "most": max(fits, default=0),
    }


def _sample[T](items: Sequence[T], size: int) -> list[T]:
    return random.Random(SEED).sample(items, min(size, len(items)))


def _good_lines(services: Services, lines: Sequence[GoldenLine]) -> Iterator[GoodLine]:
    for line in lines:
        # The free-count meters take nearly any line: refusing one says nothing.
        if line.expected[0].category is MeterCategory.REGULAR:
            good = good_line(services, line)
            if good is not None:
                yield good


def evaluate_robustness(
    services: Services, stack: ScansionStack, path: Path, size: int = 1500
) -> dict[str, Any]:
    """Every measure on ``size`` lines of the set at ``path``, the same each time."""
    chosen = _sample(load_golden(path, services), size)
    texts = [line.text for line in chosen]
    return {
        "lines": len(chosen),
        "damage": measure_damage(services, stack, list(_good_lines(services, chosen))),
        "spelling": measure_spellings(services, texts),
        "ambiguity": measure_ambiguity(services, texts),
    }
