#!/usr/bin/env python3
"""Infer the weights of unknown words from the meter of the lines they stand in.

Offline only: nothing in ``src/`` imports this, and nothing it writes changes a reading
until the user approves it.  Where the meter of a poem is known, and every word of a line
but one, the meter says what that word must weigh:

    uv run python scripts/infer_weights.py                       # data/corpus
    uv run python scripts/infer_weights.py poems.jsonl dagh.xml  # these files, JSONL or TEI
    uv run python scripts/infer_weights.py --check               # on words we know
    uv run python scripts/infer_weights.py --write               # into corrections.yaml

It writes ``inferred_candidates.jsonl`` and ``summary.md`` to ``--out``.

* A poem's meter is locked by its lines without an unknown word, if enough of them keep to
  it.  Meters that count beats (Hindi, zamzama) are left out: they fit too much.
* The word is given each weight in turn, and the engine is asked whether the line then
  fits.  So izafat, wisal, atf and the extra short at the end of a line are undone by the
  same rules that made them.
* Words that are sure join a staging lexicon, and the lines are read again with it, which
  solves some that had two unknown words.

The Pritchett set is not read unless it is named: it is what the engine is measured on.
"""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from collections.abc import Collection, Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from functools import cached_property
from itertools import groupby, product
from pathlib import Path
from typing import Final

import yaml
from propose_words import append_rows, glyphs

from aruuz.core import (
    WEIGHT_FLEX,
    WEIGHT_LONG,
    WEIGHT_SHORT,
    Lexicon,
    LexiconEntry,
    NormalizedLine,
    ReadingSource,
    ScoringConfig,
    WordReading,
)
from aruuz.scansion.compose import ScansionStack, build_stack
from aruuz.scansion.corrections import load_corrections
from aruuz.scansion.engine import UrduScansionEngine
from aruuz.scansion.indic import Indic, load_indic
from aruuz.scansion.letters import HE, VOWELS, VOWELS_AND_HE, strip_marks, strip_weightless
from aruuz.scansion.marks import fits, marked_readings
from aruuz.scansion.matcher import Target
from aruuz.scansion.normalizer import UrduNormalizer
from aruuz.scansion.persian import Persian, load_persian
from aruuz.scansion.syllables import Weights
from aruuz.scansion.taqti import follows, poem_meter

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA = PROJECT_ROOT / "data"
LEDGER = DATA / "corrections.yaml"
DONE = DATA / "corrections_done.yaml"

SHARE: Final = 0.6  # of the sure lines of a poem that must keep to its meter
_ANCHORS: Final = 3  # sure lines that lock a meter; fewer do if they fit no other
ENOUGH: Final = 3  # different lines that leave a word one weight
STRAY: Final = 0.05  # of the lines of a word that may gainsay a sure weight: misprints
_MOST_ROUNDS: Final = 8
_LONGEST: Final = 7  # syllables
_SAMPLES: Final = 5
_GHUNNA: Final = "ں"
_TEI: Final = "{http://www.tei-c.org/ns/1.0}"
_NOT_TEXT: Final = frozenset({f"{_TEI}note", f"{_TEI}rdg", f"{_TEI}metamark"})


class Tier(StrEnum):
    HIGH = "high"  # enough lines leave it one weight, and nearly every other allows that
    VARIES = "varies"  # two weights or more, each with enough lines: maybe a license
    MEDIUM = "medium"  # one weight fits every line, but few lines show it
    CONFLICT = "conflict"  # lines disagree, and one side or both has few
    LOW = "low"  # no line leaves it one weight


# --- the corpus -----------------------------------------------------------------


@dataclass(frozen=True)
class Poem:
    id: str
    lines: tuple[str, ...]


def poems_in(path: Path) -> Iterator[Poem]:
    """The poems of a corpus file: JSONL as nusakh has it, or TEI."""
    if path.suffix == ".jsonl":
        with path.open(encoding="utf-8") as file:
            rows = [json.loads(line) for line in file if line.strip()]
        if any("text" not in row for row in rows):
            raise ValueError(f"{path.name}: every row needs a text")
        for number, (poem, group) in enumerate(
            groupby(rows, key=lambda r: r.get("poem_id") or r.get("section") or "")
        ):
            yield Poem(f"{path.stem}|{poem or number}", tuple(row["text"] for row in group))
        return
    root = ET.parse(path).getroot()
    if not root.tag.startswith(_TEI):
        raise ValueError(f"{path.name}: neither JSONL nor TEI")
    for number, (at, lines) in enumerate(_verse(root, "")):
        yield Poem(f"{path.stem}|{at or number}", tuple(lines))


def _verse(div: ET.Element, at: str) -> Iterator[tuple[str, list[str]]]:
    """The lines that stand in each division itself, without those of a division in it."""
    own: list[str] = []
    inner: list[ET.Element] = []

    def walk(element: ET.Element) -> None:
        for child in element:
            if child.tag == f"{_TEI}l":
                own.append(" ".join(_text(child).split()))
            elif child.tag == f"{_TEI}div":
                inner.append(child)
            elif child.tag not in _NOT_TEXT:
                walk(child)

    walk(div)
    if own:
        yield at, own
    for child in inner:
        name = child.get("{http://www.w3.org/XML/1998/namespace}id")
        yield from _verse(child, name or f"{at}/{child.get('n', '')}")


def _text(element: ET.Element) -> str:
    parts = [element.text or ""]
    for child in element:
        parts += [_text(child) if child.tag not in _NOT_TEXT else "", child.tail or ""]
    return "".join(parts)


# --- one line -------------------------------------------------------------------


@dataclass(frozen=True)
class Residue:
    """What a line leaves for its one unknown word."""

    weights: tuple[Weights, ...]  # each makes the line fit; none if nothing does
    is_spelled: bool = True  # the letters of the word allow them


def ends_free(word: str) -> bool:
    """Whether the last syllable of a word may be long or short: not that of نگاہ."""
    if word.endswith(HE) and word[-2:-1] in VOWELS:
        return False
    return word[-1:] in VOWELS_AND_HE or word.endswith(_GHUNNA)


def shapes(word: str) -> Iterator[Weights]:
    """Every weight that a word of so many letters could have at all, shortest first."""
    longest = min(len(strip_weightless(word)), _LONGEST)
    for size in range(1, longest + 1):
        for head in product((WEIGHT_SHORT, WEIGHT_LONG), repeat=size - 1):
            if ends_free(word):
                yield (*head, WEIGHT_FLEX)
                continue
            yield (*head, WEIGHT_LONG)
            if head[-1:] == (WEIGHT_LONG,):  # no word ends in a consonant after a short
                yield (*head, WEIGHT_SHORT)


def solve(
    stack: ScansionStack,
    line: NormalizedLine,
    readings: tuple[WordReading, ...],
    index: int,
    target: Target,
    config: ScoringConfig,
) -> Residue:
    """The weights of word ``index`` with which the line is in the target meter.

    First those that its letters allow.  Only if none of them fits is every other tried."""
    word = strip_marks(line.words[index].surface)

    def fitting(tried: Iterable[Weights]) -> tuple[Weights, ...]:
        found: list[Weights] = []
        for weights in tried:
            own = WordReading(index, weights, ReadingSource.LEXICON)
            whole = (*readings[:index], own, *readings[index + 1 :])
            if stack.matcher.fit(line, whole, target, config) is not None:
                found.append(weights)
        return tuple(found)

    if spelled := fitting(marked_readings(word)):
        return Residue(spelled)
    return Residue(fitting(shapes(word)), is_spelled=False)


# --- one word, over all its lines ------------------------------------------------


@dataclass(frozen=True)
class Sighting:
    poem: str
    text: str
    key: str  # its bare letters: the same line in two editions counts once
    residue: Residue


@dataclass(frozen=True)
class Candidate:
    word: str
    tier: Tier
    weights: tuple[Weights, ...]  # the best supported first
    support: Mapping[Weights, int]  # lines that each weight fits
    decided: Mapping[Weights, int]  # lines that it alone fits
    sightings: tuple[Sighting, ...]
    unsolved: int  # lines that no weight brings into the meter

    @property
    def exceptions(self) -> tuple[Sighting, ...]:
        """The lines that the first weight does not fit, though another does."""
        return tuple(s for s in self.sightings if self.weights[0] not in s.residue.weights)

    @property
    def poems(self) -> int:
        """Poems with a line that leaves the word only its first weight."""
        first = self.weights[:1]
        return len({s.poem for s in self.sightings if s.residue.weights == first})


def judge(word: str, seen: Iterable[Sighting], enough: int = ENOUGH) -> Candidate | None:
    """What the lines say of a word together; ``None`` if none of them says anything."""
    lines = tuple({s.key: s for s in reversed([*seen])}.values())[::-1]
    solved = tuple(s for s in lines if s.residue.weights)
    if not solved:
        return None
    support = Counter(w for s in solved for w in s.residue.weights)
    decided = Counter(s.residue.weights[0] for s in solved if len(s.residue.weights) == 1)
    ranked = sorted(support, key=lambda w: (-decided[w], -support[w], len(w), w))
    unsolved = len(lines) - len(solved)
    spelled = all(s.residue.is_spelled for s in solved if ranked[0] in s.residue.weights)
    against = len(solved) - support[ranked[0]]
    everywhere = [w for w in ranked if support[w] == len(solved)]
    enough_show = decided[ranked[0]] >= enough and unsolved < decided[ranked[0]]
    if enough_show and spelled and against <= STRAY * len(solved):
        tier, weights = Tier.HIGH, (ranked[0],)
    elif len(decided) > 1:
        tier = Tier.VARIES if min(decided.values()) >= enough else Tier.CONFLICT
        weights = tuple(w for w in ranked if decided[w])
    elif decided:
        tier, weights = (Tier.CONFLICT, tuple(ranked)) if against else (Tier.MEDIUM, (ranked[0],))
    elif len(everywhere) == 1 and len(solved) > 1:  # each leaves several, all of them one
        tier, weights = Tier.MEDIUM, (everywhere[0],)
    else:
        tier, weights = Tier.LOW, tuple(ranked)
    return Candidate(word, tier, weights, support, decided, solved, unsolved)


# --- the corpus, round after round ------------------------------------------------


class StagedLexicon:
    """The lexicon with the words inferred so far, and without those that are hidden."""

    def __init__(
        self, base: Lexicon, staged: Mapping[str, Weights], hidden: Collection[str] = ()
    ) -> None:
        self._base = base
        self._staged = staged
        self._hidden = hidden

    def lookup(self, surface: str) -> LexiconEntry | None:
        if surface not in self._hidden and (entry := self._base.lookup(surface)):
            return entry
        weights = self._staged.get(surface)
        return LexiconEntry(surface, surface, (weights,)) if weights else None

    def query_by_weights(self, weights: Sequence[int]) -> tuple[LexiconEntry, ...]:
        return self._base.query_by_weights(weights)


@dataclass
class Plight:
    """Why an unknown word is not solved, by the lines it stands in."""

    lines: int = 0
    no_meter: int = 0  # the poem has none that is sure
    others: int = 0  # another word of the line is unknown too

    def reason(self, candidate: Candidate | None) -> str:
        if candidate is not None:
            return f"{candidate.tier}: " + ", ".join(map(glyphs, candidate.weights[:3]))
        most = max((self.no_meter, "meter not sure"), (self.others, "other unknown words"))
        return most[1] if most[0] else "no weight fits the meter"


@dataclass(frozen=True)
class Round:
    staged: Mapping[str, Weights]  # what it read the lines with
    poems: int
    locked: int
    lines: int
    by_unknown: Mapping[int, int]  # lines, by how many unknown words they have
    unknown: Counter[str]
    candidates: Mapping[str, Candidate]
    plights: Mapping[str, Plight]

    @property
    def high(self) -> dict[str, Weights]:
        return {w: c.weights[0] for w, c in self.candidates.items() if c.tier is Tier.HIGH}


@dataclass
class Expander:
    stack: ScansionStack
    share: float = SHARE
    enough: int = ENOUGH
    config: ScoringConfig = field(default_factory=ScoringConfig)
    skipped: Collection[str] = ()  # lines known to be misprinted
    _solved: dict[tuple[object, ...], Residue] = field(
        default_factory=dict[tuple[object, ...], Residue]
    )
    _targets: dict[str, Target] = field(default_factory=dict[str, Target])

    @cached_property
    def _origins(self) -> tuple[Persian, Indic]:
        return Persian(load_persian(DATA)), Indic(load_indic(DATA))

    def is_unknown(self, reading: WordReading, word: str, lexicon: Lexicon) -> bool:
        """Whether a word is only guessed: neither on record nor a form of one that is."""
        if reading.source is not ReadingSource.HEURISTIC or not word.isalpha() or len(word) < 2:
            return False
        return not any(o.forms.get(word) or o.derived(word, lexicon) for o in self._origins)

    def rounds(self, poems: Sequence[Poem], most: int = _MOST_ROUNDS) -> Iterator[Round]:
        """Reads the poems again with what each round has found, until that is nothing new.
        A word that new lines gainsay leaves the staging lexicon for good."""
        staged: dict[str, Weights] = {}
        dropped: set[str] = set()
        for _ in range(most):
            found = self.read(poems, staged)
            yield found
            dropped |= {w for w, weights in staged.items() if found.high.get(w) != weights}
            sure = {w: weights for w, weights in found.high.items() if w not in dropped}
            if sure == staged:
                return
            staged = sure

    def read(
        self, poems: Sequence[Poem], staged: Mapping[str, Weights], hidden: Collection[str] = ()
    ) -> Round:
        """One pass.  A staged word is solved again wherever all the others are known, so
        that a line which gainsays it is heard.  ``hidden``: known words to
        solve as if the dictionary did not have them."""
        lexicon = StagedLexicon(self.stack.lexicon, staged, hidden)
        engine = UrduScansionEngine(
            UrduNormalizer(), self.stack.scanner, lexicon, self.stack.matcher
        )
        seen: dict[str, list[Sighting]] = defaultdict(list)
        plights: dict[str, Plight] = defaultdict(Plight)
        unknown: Counter[str] = Counter()
        by_unknown: Counter[int] = Counter()
        locked = lines = 0
        for poem in poems:
            texts = [t for t in poem.lines if t.strip() and t not in self.skipped]
            results = engine.scan_lines(texts, self.config)
            words = [[strip_marks(w.surface) for w in r.line.words] for r in results]
            open_at = [
                {
                    i
                    for i, (word, reading) in enumerate(zip(own, r.readings, strict=True))
                    if self.is_unknown(reading, word, lexicon) and _is_whole(r.line, i)
                }
                for own, r in zip(words, results, strict=True)
            ]
            lines += len(texts)
            by_unknown.update(map(len, open_at))
            sure = [r for r, at in zip(results, open_at, strict=True) if r.readings and not at]
            meter = poem_meter(results)
            kept = [r for r in sure if meter is not None and follows(r, meter)]
            if (
                meter is not None
                and not self.stack.matcher.is_free_count(meter.slug)
                and kept
                and len(kept) > self.share * len(sure)
                and (len(kept) >= _ANCHORS or not any(r.rivals for r in kept))
            ):
                target = self._target(meter.slug)
                locked += 1
            else:
                target = None
            for own, at, result in zip(words, open_at, results, strict=True):
                asked = at | {i for i, w in enumerate(own) if w in staged or w in hidden}
                for i in sorted(asked):
                    word = own[i]
                    unknown[word] += i in at
                    plight = plights[word]
                    plight.lines += 1
                    if target is None or meter is None:
                        plight.no_meter += 1
                    elif at - {i}:
                        plight.others += 1
                    else:
                        residue = self._solve(result.line, result.readings, i, meter.slug, target)
                        key = "".join(own)
                        seen[word].append(Sighting(poem.id, result.line.raw, key, residue))
        judged = {word: judge(word, each, self.enough) for word, each in seen.items()}
        return Round(
            dict(staged),
            len(poems),
            locked,
            lines,
            by_unknown,
            +unknown,
            {word: c for word, c in judged.items() if c is not None},
            plights,
        )

    def _target(self, slug: str) -> Target:
        """A meter with all that counts as the same."""
        matcher = self.stack.matcher
        family = matcher.family(slug)
        if family not in self._targets:
            slugs = (m.slug for m in self.stack.registry.meters())
            self._targets[family] = matcher.target(s for s in slugs if matcher.family(s) == family)
        return self._targets[family]

    def _solve(
        self,
        line: NormalizedLine,
        readings: tuple[WordReading, ...],
        index: int,
        slug: str,
        target: Target,
    ) -> Residue:
        others = (*readings[:index], *readings[index + 1 :])
        key = (line.raw, index, self.stack.matcher.family(slug), others)
        if key not in self._solved:
            self._solved[key] = solve(self.stack, line, readings, index, target, self.config)
        return self._solved[key]


def _is_whole(line: NormalizedLine, i: int) -> bool:
    """Not the half of a word that the engine cuts at its noon: سینک|ڑوں."""
    words = line.words
    after_cut = i > 0 and words[i - 1].span.end == words[i].span.start
    return not after_cut and not (
        i + 1 < len(words) and words[i].span.end == words[i + 1].span.start
    )


# --- what comes out ---------------------------------------------------------------


def as_row(candidate: Candidate, now: Sequence[Weights]) -> dict[str, object]:
    """A line of ``inferred_candidates.jsonl``."""
    first = candidate.weights[0]
    telling = sorted(candidate.sightings, key=lambda s: s.residue.weights != (first,))
    return {
        "word": candidate.word,
        "weights": [glyphs(w) for w in candidate.weights],
        "tier": candidate.tier.value,
        "count": len(candidate.sightings),
        "decided": {glyphs(w): n for w, n in candidate.decided.items()},
        "support": {glyphs(w): n for w, n in candidate.support.items()},
        "poems": candidate.poems,
        "unsolved": candidate.unsolved,
        "exceptions": [_sample(s) for s in candidate.exceptions[:_SAMPLES]],
        "spelling_agrees": all(
            s.residue.is_spelled for s in candidate.sightings if first in s.residue.weights
        ),
        "engine_now": [glyphs(w) for w in now],
        "engine_agrees": fits(first, now[0]),
        "samples": [_sample(s) for s in telling[:_SAMPLES]],
    }


def _sample(sighting: Sighting) -> dict[str, object]:
    leaves = [glyphs(w) for w in sighting.residue.weights]
    return {"poem": sighting.poem, "misra": sighting.text, "leaves": leaves}


def summary(rounds: Sequence[Round], rows: Sequence[Mapping[str, object]], top: int) -> str:
    first, last = rounds[0], rounds[-1]
    out = [
        "# Weights inferred from the meter",
        "",
        f"{first.poems:,} poems, {first.lines:,} lines.",
        "",
        "| Round | Staged words | Poems with a sure meter | Unknown words | Their occurrences "
        "| Lines with 1 | Lines with 2 or more |",
        "|---|---|---|---|---|---|---|",
    ]
    for number, each in enumerate(rounds, 1):
        several = sum(n for size, n in each.by_unknown.items() if size > 1)
        out.append(
            f"| {number} | {len(each.staged)} | {each.locked} | {len(each.unknown):,} "
            f"| {each.unknown.total():,} | {each.by_unknown.get(1, 0):,} | {several:,} |"
        )
    before, after = first.unknown.total(), last.unknown.total()
    if before:
        out += [
            "",
            f"Occurrences of unknown words: {before:,} to {after:,} "
            f"({(before - after) / before:.1%} fewer).",
        ]
    tiers = Counter(str(row["tier"]) for row in rows)
    agree = Counter(str(row["tier"]) for row in rows if row["engine_agrees"])
    out += ["", "| Tier | Words | The engine's guess is the same |", "|---|---|---|"]
    out += [f"| {t} | {tiers[t]:,} | {agree[t]:,} |" for t in Tier]
    out += [
        "",
        f"## The {top} commonest words still unknown",
        "",
        "| Word | Lines | Why |",
        "|---|---|---|",
    ]
    for word, count in last.unknown.most_common(top):
        reason = last.plights[word].reason(last.candidates.get(word))
        out.append(f"| {word} | {count} | {reason} |")
    return "\n".join(out) + "\n"


def as_yaml(row: Mapping[str, object], candidate: Candidate) -> str:
    """A row of corrections.yaml, with what the reviewer should see above it."""
    now = " or ".join(map(str, row["engine_now"]))  # type: ignore[arg-type]
    first = candidate.weights[0]
    example = next(s for s in candidate.sightings if s.residue.weights == (first,))
    return (
        f"  # by the meter of {candidate.decided[first]} lines in {candidate.poems} poems, "
        f"now guessed {now}.  {example.text}\n"
        f'  - {{word: {candidate.word}, weights: ["{glyphs(first)}"], status: proposed}}\n'
    )


# --- how far it can be trusted -----------------------------------------------------


def check(expander: Expander, poems: Sequence[Poem], sample: int) -> dict[Tier, Counter[str]]:
    """Infers words that the dictionary has as if it did not, and compares."""
    lexicon, normalizer = expander.stack.lexicon, UrduNormalizer()
    counts = Counter(
        strip_marks(word.surface)
        for poem in poems
        for text in poem.lines
        for word in normalizer.normalize(text).words
    )
    known = [w for w, n in counts.items() if ENOUGH <= n <= 30 and len(w) > 2 and w.isalpha()]
    known = sorted(w for w in known if lexicon.lookup(w))
    hidden = frozenset(known[:: max(1, len(known) // sample)])
    found: dict[Tier, Counter[str]] = defaultdict(Counter)
    without = StagedLexicon(lexicon, {}, hidden)
    for word, candidate in expander.read(poems, {}, hidden).candidates.items():
        entry = lexicon.lookup(word) if word in hidden else None
        if entry is None:
            continue
        right = any(fits(candidate.weights[0], r) for r in entry.readings)
        found[candidate.tier]["right" if right else "wrong"] += 1
        (guess, *_) = expander.stack.scanner.read(normalizer.normalize(word), without)
        found[candidate.tier]["guessed"] += any(fits(guess.weights, r) for r in entry.readings)
        if not right and candidate.tier is Tier.HIGH:
            ours, theirs = glyphs(candidate.weights[0]), " ".join(map(glyphs, entry.readings))
            print(f"{word}: inferred {ours}, dictionary {theirs}")
    return found


def main() -> None:
    ap = argparse.ArgumentParser(description="Infer the weights of unknown words by the meter.")
    ap.add_argument("corpus", type=Path, nargs="*", help="JSONL or TEI; default: data/corpus")
    ap.add_argument("--out", type=Path, default=PROJECT_ROOT / ".snapshots" / "inferred")
    ap.add_argument(
        "--share", type=float, default=SHARE, help="of a poem's sure lines in its meter"
    )
    ap.add_argument("--least", type=int, default=ENOUGH, help="lines that make a weight sure")
    ap.add_argument("--rounds", type=int, default=_MOST_ROUNDS)
    ap.add_argument("--top", type=int, default=30, help="unknown words in the summary")
    ap.add_argument(
        "--check",
        type=int,
        nargs="?",
        const=1500,
        metavar="WORDS",
        help="infer so many words of the dictionary instead, and compare",
    )
    ap.add_argument(
        "--write",
        action="store_true",
        help="add the sure words that the engine guesses otherwise to corrections.yaml",
    )
    args = ap.parse_args()
    paths = args.corpus or sorted((DATA / "corpus").glob("*.jsonl"))
    if not paths:
        raise SystemExit("no corpus: run scripts/fetch_corpus.py, or name a file")
    if args.rounds < 1 or args.least < 1 or not 0 < args.share < 1:
        raise SystemExit("--rounds and --least must be 1 or more, --share between 0 and 1")
    try:
        poems = [poem for path in paths for poem in poems_in(path)]
    except (OSError, ValueError, ET.ParseError) as error:
        raise SystemExit(f"error: {error}") from error
    misprints = yaml.safe_load((DATA / "corruptions.yaml").read_text(encoding="utf-8"))
    skipped = {row["text"] for row in misprints["corruptions"]}
    expander = Expander(build_stack(DATA), args.share, args.least, skipped=skipped)

    if args.check:
        for tier, found in sorted(check(expander, poems, args.check).items()):
            total = found["right"] + found["wrong"]
            print(
                f"{tier}: {found['right']} of {total} right ({found['right'] / total:.1%}); "
                f"the engine's guess {found['guessed']} ({found['guessed'] / total:.1%})"
            )
        return

    rounds: list[Round] = []
    for each in expander.rounds(poems, args.rounds):
        rounds.append(each)
        print(f"round {len(rounds)}: {len(each.high)} words sure", file=sys.stderr)
    last = rounds[-1]
    order = {tier: i for i, tier in enumerate(Tier)}
    ranked = sorted(
        last.candidates.values(), key=lambda c: (order[c.tier], -len(c.sightings), c.word)
    )
    normalizer, rows = UrduNormalizer(), []
    for candidate in ranked:
        line = normalizer.normalize(candidate.word)
        read = expander.stack.scanner.read(line, expander.stack.lexicon)
        now = [read[0].weights, *read[0].alternatives] if len(read) == 1 else [(WEIGHT_FLEX,)]
        rows.append(as_row(candidate, now))
    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "inferred_candidates.jsonl").open("w", encoding="utf-8") as file:
        file.writelines(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
    text = summary(rounds, rows, args.top)
    (args.out / "summary.md").write_text(text, encoding="utf-8")
    print(text)
    print(f"written to {args.out}", file=sys.stderr)

    if args.write:
        listed = {row.surface for row in load_corrections(LEDGER, DONE)}
        new = [
            as_yaml(row, candidate)
            for row, candidate in zip(rows, ranked, strict=True)
            if candidate.tier is Tier.HIGH
            and not row["engine_agrees"]
            and candidate.word not in listed
        ]
        if new:
            append_rows(LEDGER, new)
        print(f"{len(new)} rows added to {LEDGER} as proposed", file=sys.stderr)


if __name__ == "__main__":
    main()
