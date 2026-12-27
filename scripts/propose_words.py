#!/usr/bin/env python3
"""Propose readings, from Wiktionary, for words that the engine can only guess.

Offline only: nothing in ``src/`` imports this, and what it writes changes nothing until
the user approves it.  It reads the JSONL extracts of kaikki.org, downloaded by hand
from https://kaikki.org/dictionary/<Language>/kaikki.org-dictionary-<Language>.jsonl
for Urdu, Hindi, Persian and Arabic; those that are not in the folder are left out.

    uv run python scripts/propose_words.py ~/kaikki                    # only shows them
    uv run python scripts/propose_words.py ~/kaikki --text poems.txt   # words of a file
    uv run python scripts/propose_words.py ~/kaikki --write            # into corrections.yaml
    uv run python scripts/propose_words.py ~/kaikki --check            # against the dictionary

A word is looked for if it is not in the lexicon and is no form of a word there.  A word
that has a row already, waiting or decided, is never proposed again.

The weights come from the transliteration, which shows every vowel (सँवरना, sãvarnā).
The text of Wiktionary is under CC BY-SA 4.0; each row names the form it rests on.
"""

from __future__ import annotations

import argparse
import json
import re
import sqlite3
import sys
import unicodedata
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator, Mapping
from contextlib import closing
from dataclasses import dataclass, replace
from functools import cache
from itertools import pairwise
from pathlib import Path
from typing import Any, Final

from aruuz.core import ReadingSource, WordReading
from aruuz.scansion.compose import ScansionStack, build_stack
from aruuz.scansion.corrections import load_corrections
from aruuz.scansion.indic import Indic, load_indic
from aruuz.scansion.letters import strip_marks
from aruuz.scansion.normalizer import UrduNormalizer, surface_of
from aruuz.scansion.persian import Persian, load_persian
from aruuz.scansion.syllables import Weights

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA = PROJECT_ROOT / "data"
LEDGER = DATA / "corrections.yaml"
DONE = DATA / "corrections_done.yaml"
LANGUAGES: Final = ("Urdu", "Hindi", "Persian", "Arabic")  # the first that has a word is asked
_NOT_USED: Final = {"Arabic": {"verb", "root", "suffix", "prefix"}}  # verbs come with their endings
_MOST_READINGS: Final = 3

_MACRON, _TILDE, _CIRCUMFLEX = "\u0304", "\u0303", "\u0302"
_LONG, _SHORT, _CONSONANT = "V", "v", "c"
_ALWAYS_LONG: Final = {"Urdu": "eo", "Hindi": "eo", "Persian": "", "Arabic": ""}
_VOWELS: Final = "aeiou"
_AIN: Final = "\u0294"  # ain or hamza, however it is transliterated
# After a long vowel and before these a noon only nasalizes, in Indic words: ڈھونڈ, چاند.
# Before t it may be the root's own (جانتا), and before k (جانکاری).
_AFTER_NASAL: Final = frozenset("dgjcbp")
_PLURALS: Final = ("وں", "یں")
_INDIC: Final = frozenset({"Urdu", "Hindi"})
_WRITTEN_LONG: Final = frozenset("اآویے")
_ANUSVARA: Final = frozenset("ंँ")
_TANWEEN: Final = re.compile("[\u064b-\u064d]$")


@dataclass(frozen=True)
class Unit:
    kind: str  # long vowel, short vowel or consonant
    sound: str
    nasal: bool = False


@dataclass(frozen=True)
class Found:
    language: str
    form: str  # as the source has it, with its transliteration
    weights: Weights
    doubled: bool  # it has a tashdid, which Urdu may drop

    @property
    def code(self) -> str:
        return glyphs(self.weights)


@dataclass(frozen=True)
class Proposal:
    word: str
    count: int
    example: str
    now: tuple[Weights, ...]
    found: tuple[Found, ...]


def glyphs(weights: Weights) -> str:
    return "".join("x-="[w] for w in weights)


# --- from a transliteration to weights ------------------------------------------


def units_of(roman: str, language: str, word: str) -> list[Unit]:
    """The sounds of a transliteration, one unit for each."""
    text = unicodedata.normalize("NFD", roman.lower()).replace("ʷ", "w")
    # the silent waw of خواب and خوش
    text = re.sub("(?<=x)[wv](?=[aeiou])", "", text)
    text = re.sub("['\u2019\u02bc\u2018\u02be\u02bf\u0295\u0294]", _AIN, text)
    chars = [(m[0][0], m[0][1:]) for m in re.finditer(r"[^\W\d_][\u0300-\u036f]*", text)]
    aspirates = word.count("ھ")
    units: list[Unit] = []
    i = 0
    while i < len(chars):
        letter, marks = chars[i]
        following = chars[i + 1] if i + 1 < len(chars) else ("", "")
        if letter not in _VOWELS:
            if letter == "h" and aspirates and units and units[-1].kind == _CONSONANT:
                aspirates -= 1  # one letter with ھ
                units[-1] = Unit(_CONSONANT, units[-1].sound + "h")
            else:
                units.append(Unit(_CONSONANT, letter + marks))
            i += 1
            continue
        long = _MACRON in marks or letter in _ALWAYS_LONG[language]
        nasal = _TILDE in marks
        glide = language in _INDIC and letter == "a" and following[0] in ("i", "u")
        if glide and not long and _MACRON not in following[1]:  # ہے is hai; but gaī is two
            long, nasal = True, nasal or _TILDE in following[1]
            i += 1
        units.append(Unit(_LONG if long else _SHORT, letter, nasal))
        i += 1
    return units


def weights_of(roman: str, language: str, word: str, raw: str = "") -> tuple[Weights, bool]:
    """Weights of an Urdu word by its transliteration, and whether it has a tashdid.
    Empty if the transliteration does not show which vowels are long."""
    if _CIRCUMFLEX in unicodedata.normalize("NFD", roman) and language == "Persian":
        return (), False  # the vowels of Tehran
    units = units_of(roman, language, word)
    units = _as_urdu_ends(units, word)
    if not any(u.kind != _CONSONANT for u in units):
        return (), False
    written = _WRITTEN_LONG & set(word[1:].replace("خو", "خ") if word[:2] != "خو" else word[2:])
    shows_length = any(u.kind == _LONG for u in units) or not written
    if language == "Persian" and not shows_length:
        return (), False
    anusvara = language not in _INDIC or not _ANUSVARA.isdisjoint(raw)

    weights: list[int] = []
    doubled = False
    vowels = [i for i, u in enumerate(units) if u.kind != _CONSONANT]
    for n, at in enumerate(vowels):
        last = n == len(vowels) - 1
        end = len(units) if last else vowels[n + 1]
        coda = units[at + 1 : end]
        doubled |= any(_same(a, b) for a, b in pairwise(coda))
        if not last:
            coda = coda[:-1]  # it opens the next syllable
        elif len(coda) > 1 and _same(coda[-2], coda[-1]):
            coda = coda[:-1]  # حق is haq
        long = units[at].kind == _LONG
        after = units[at + 2].sound[0] if at + 2 < len(units) else ""
        nasal = anusvara or after in _AFTER_NASAL
        if long and coda and coda[0].sound[0] == "n" and nasal and (len(coda) > 1 or not last):
            coda = coda[1:]  # چاند, خواندہ
        if last and not coda and (long or word.endswith("ہ")):
            weights.append(0)
        elif long:  # of two that close دوست one counts
            weights += [2, *([1] if coda else [])]
        else:
            weights += [[1], [2], [2, 1]][min(len(coda), 2)]
    return tuple(weights), doubled


def _as_urdu_ends(units: list[Unit], word: str) -> list[Unit]:
    """Arabic endings as Urdu says them: عربی for ʕarabiyy, and سما for samā with a hamza."""
    sounds = [u.sound for u in units]
    short = len(units) > 1 and units[-2].kind == _SHORT
    if word.endswith("ہ") and sounds[-2:] == ["a", "h"] and len(sounds) > 3 and short:
        return units[:-1]  # گیارہ, gyārah
    if sounds[-3:] in (["i", "y", "y"], ["u", "w", "w"]):
        return [*units[:-3], Unit(_LONG, sounds[-3])]
    if sounds[-1:] == [_AIN] and word[-1] != "ع" and len(units) > 1 and units[-2].kind == _LONG:
        return units[:-1]
    if word.endswith("ں") and sounds[-1:] and sounds[-1][0] in "nm":
        return units[:-1]
    return units


def _same(a: Unit, b: Unit) -> bool:
    return a.sound == b.sound.removesuffix("h") or a.sound == b.sound


# --- the extracts ---------------------------------------------------------------


def spellings_in(entry: Mapping[str, Any], language: str) -> Iterator[tuple[str, str, str]]:
    """Urdu spelling, form in the source and transliteration, of a word and its forms."""
    forms = [f for f in entry.get("forms", ()) if f.get("form")]
    romans = [f["form"] for f in forms if "romanization" in f.get("tags", ())]
    if language == "Hindi":
        for form in forms:
            if form.get("tags") == ["Urdu"]:
                yield from ((form["form"], entry["word"], roman) for roman in romans[:1])
        return
    if language == "Arabic":  # nor its duals and cases, which look like Urdu verbs: دیتا
        forms = [f for f in forms if "plural" in f.get("tags", ()) and "ar-infl" not in str(f)]
        forms = [f for f in forms if not {"definite", "construct"} & set(f.get("tags", ()))]
    canonical = (f["form"] for f in entry.get("forms", ()) if "canonical" in f.get("tags", ()))
    raw = next(canonical, entry["word"])
    for roman in romans:
        yield entry["word"], raw, roman
    for form in forms:
        if roman := form.get("roman"):
            yield form["form"], form["form"], roman


def urdu_spellings(word: str) -> Iterator[tuple[str, str]]:
    """A word as Urdu writes it, and what it adds to the sound: محبة is محبت or محبہ."""
    if strip_marks(word).endswith("ة"):
        stem = strip_marks(word)[:-1]
        yield surface_of(stem + "ت"), "t"
        yield surface_of(stem + "ہ"), ""
    else:
        yield strip_marks(surface_of(word)), ""


def _looks_arabic(word: str) -> bool:
    return not _decomposers()[0].rules.origin.letters.isdisjoint(word)


def _loses_vowel(word: str, language: str) -> bool:
    """سمجھو is given as samajho and said sam-jho; قدموں is qad-moN, seldom qa-da-moN."""
    indic = language in _INDIC and not _looks_arabic(word)
    return indic or word.endswith(_PLURALS)


def look_up(folder: Path, wanted: Iterable[str]) -> dict[str, tuple[Found, ...]]:
    """What the extracts say of these words, by the first language that has them."""
    left = set(wanted)
    known: dict[str, tuple[Found, ...]] = {}
    for language in LANGUAGES:
        path = folder / f"{language}.jsonl"
        if not path.is_file():
            path = folder / f"kaikki.org-dictionary-{language}.jsonl"
        if not path.is_file():
            print(f"left out, not in the folder: {language}.jsonl", file=sys.stderr)
            continue
        here: dict[str, dict[Weights, Found]] = defaultdict(dict)
        with path.open(encoding="utf-8") as lines:
            for line in lines:
                entry = json.loads(line)
                if entry.get("pos") in _NOT_USED.get(language, ()):
                    continue
                for spelled, raw, roman in spellings_in(entry, language):
                    if _TANWEEN.search(raw):
                        continue
                    said = roman.split("/")[0].strip()  # the classical one before Tehran's
                    for word, added in urdu_spellings(spelled):
                        if word not in left or (language == "Arabic" and not _looks_arabic(word)):
                            continue
                        weights, doubled = weights_of(said + added, language, word, raw)
                        found = Found(language, f"{raw} ({said})", weights, doubled)
                        if weights[-3:] == (1, 1, 0) and _loses_vowel(word, language):
                            short = (*weights[:-3], 2, 0)
                            here[word].setdefault(short, replace(found, weights=short))
                        if weights:
                            here[word].setdefault(weights, found)
        for word, by_weights in here.items():
            known[word] = tuple(by_weights.values())[:_MOST_READINGS]
        left -= known.keys()
    return known


# --- what to ask for, and what to do with the answers ---------------------------


def unknown_words(stack: ScansionStack, lines: Iterable[str]) -> dict[str, tuple[int, str]]:
    """The words of these lines that are only guessed: how often, and in what line."""
    normalizer = UrduNormalizer()
    counts: Counter[str] = Counter()
    example: dict[str, str] = {}
    for line in lines:
        normalized = normalizer.normalize(line)
        for word in normalized.words:
            bare = strip_marks(word.surface)
            counts[bare] += 1
            example.setdefault(bare, line.strip())
    return {
        word: (count, example[word])
        for word, count in counts.most_common()
        if len(word) > 1 and word.isalpha() and is_guessed(stack, word)
    }


def is_guessed(stack: ScansionStack, word: str) -> bool:
    if stack.lexicon.lookup(word) is not None:
        return False
    if any(d.forms.get(word) or d.derived(word, stack.lexicon) for d in _decomposers()):
        return False
    read = _read(stack, word)  # جھانکتے is read as two
    return len(read) == 1 and read[0].source is ReadingSource.HEURISTIC


@cache
def _decomposers() -> tuple[Persian, Indic]:
    return Persian(load_persian(DATA)), Indic(load_indic(DATA))


def _read(stack: ScansionStack, word: str) -> tuple[WordReading, ...]:
    return stack.scanner.read(UrduNormalizer().normalize(word), stack.lexicon)


def propose(
    stack: ScansionStack, folder: Path, lines: Iterable[str], ledger: Path
) -> tuple[list[Proposal], int, int]:
    """New rows, how many words were asked for, and how many the sources read as we do."""
    listed = {row.surface for row in load_corrections(ledger, DONE)}
    asked = {w: seen for w, seen in unknown_words(stack, lines).items() if w not in listed}
    known = look_up(folder, asked)
    rows: list[Proposal] = []
    agreed = 0
    for word, (count, example) in asked.items():
        if word not in known:
            continue
        (read,) = _read(stack, word)
        now = (read.weights, *read.alternatives)
        if known[word][0].weights == now[0]:
            agreed += 1  # the guess is right, and there is nothing to review
            continue
        rows.append(Proposal(word, count, example, now, known[word]))
    return rows, len(asked), agreed


def as_yaml(row: Proposal) -> str:
    """A row of corrections.yaml, with what the reviewer should see above it."""
    first = row.found[0]
    now = " or ".join(glyphs(w) for w in row.now)
    note = "; it has a tashdid, which Urdu may drop" if first.doubled else ""
    codes = ", ".join(f'"{found.code}"' for found in row.found)
    form = json.dumps(first.form, ensure_ascii=False)
    return (
        f"  # {row.count}x, now guessed {now}{note}.  {row.example}\n"
        f"  - {{word: {row.word}, weights: [{codes}], status: proposed,\n"
        f"     source: {{language: {first.language}, lexicon: Wiktionary (kaikki.org), "
        f"form: {form}}}}}\n"
    )


def write(ledger: Path, rows: Iterable[Proposal]) -> None:
    append_rows(ledger, map(as_yaml, rows))


def append_rows(ledger: Path, rows: Iterable[str]) -> None:
    """Adds rows at the end.  What is there is not touched."""
    before = ledger.read_text(encoding="utf-8")
    head = before.replace("\ncorrections: []", "\ncorrections:").rstrip()
    ledger.write_text(head + "\n\n" + "\n".join(rows), encoding="utf-8")
    try:
        load_corrections(ledger, DONE)
    except Exception:
        ledger.write_text(before, encoding="utf-8")
        raise


def check(stack: ScansionStack, folder: Path, words: Iterable[str]) -> dict[str, Counter[str]]:
    """How often each language agrees with the dictionary on words that both have."""
    result: dict[str, Counter[str]] = defaultdict(Counter)
    for word, found in look_up(folder, words).items():
        entry = stack.lexicon.lookup(word)
        assert entry is not None
        first = found[0].weights
        kind = "same" if any(_fits(first, r) for r in entry.readings) else "different"
        result[found[0].language][kind] += 1
        if kind == "different" and len(_DIFFERENT) < 60:
            ours = " ".join(map(glyphs, entry.readings))
            _DIFFERENT.append(f"{word}: {found[0].form} {found[0].code}, dictionary {ours}")
    return result


_DIFFERENT: Final[list[str]] = []


def _fits(a: Weights, b: Weights) -> bool:
    return len(a) == len(b) and all(x == y or 0 in (x, y) for x, y in zip(a, b, strict=True))


def corpus_lines() -> Iterator[str]:
    """The poems this project scans: data/corpus, and the golden set."""
    from aruuz.adapters.corpus import load_corpus

    for book in load_corpus(DATA / "corpus").books:
        for poem in book.poems:
            yield from poem.lines
    with (PROJECT_ROOT / "tests" / "golden" / "pritchett.jsonl").open(encoding="utf-8") as rows:
        yield from (json.loads(row)["raw"] for row in rows)


def main() -> None:
    ap = argparse.ArgumentParser(description="Propose readings for words that are guessed.")
    ap.add_argument("folder", type=Path, help="folder of the kaikki.org extracts")
    ap.add_argument("--text", type=Path, nargs="+", help="files of verse; default: the corpora")
    ap.add_argument("--least", type=int, default=1, help="only words found so many times")
    ap.add_argument("--write", action="store_true", help="add the rows to corrections.yaml")
    ap.add_argument("--check", action="store_true", help="compare with the dictionary instead")
    args = ap.parse_args()
    if not args.folder.is_dir():
        raise SystemExit(f"no such folder: {args.folder}")
    stack = build_stack(DATA)

    if args.check:
        with closing(sqlite3.connect(DATA / "aruuz_nigar.db")) as db:
            words = [w for (w,) in db.execute("SELECT surface FROM words")]
        words = [w for w in words if len(w) > 1 and w.isalpha()]
        for language, found in check(stack, args.folder, words).items():
            share = found["same"] / found.total()
            print(f"{language}: {found['same']} of {found.total()} words the same ({share:.1%})")
        print("\n".join(_DIFFERENT))
        return

    if args.text:
        lines = [line for path in args.text for line in path.read_text("utf-8").splitlines()]
    else:
        lines = list(corpus_lines())
    rows, asked, agreed = propose(stack, args.folder, lines, LEDGER)
    rows = [row for row in rows if row.count >= args.least]
    print("\n".join(map(as_yaml, rows)))
    print(f"{asked} guessed words; {agreed} guesses confirmed, {len(rows)} rows", file=sys.stderr)
    if args.write and rows:
        write(LEDGER, rows)
        print(f"added to {LEDGER} as proposed", file=sys.stderr)
    elif rows:
        print("dry run: nothing written (--write adds them)", file=sys.stderr)


if __name__ == "__main__":
    main()
