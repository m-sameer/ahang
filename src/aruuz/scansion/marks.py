"""Written marks as constraints on the readings of a word.

A reader who prints کرّاری or مَرکب says how the word is to be read.  The dictionary
is asked without marks, so its readings are held against the marks here:

* marks that a spelling on record shares, or that it does not contradict, change
  nothing;
* a tashdid, a jazm or a ghunna mark that contradicts it rules the reading out;
* a short vowel that contradicts it only puts the marked reading first, because
  printed vowels can be wrong (ruling of the user, 2026-12-25).

Texts often set a tashdid one letter off (میّسر for میسّر), so one beside the place
where the dictionary has it is taken for the same.
"""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import replace
from itertools import product
from math import prod
from typing import Final

from aruuz.core import WEIGHT_FLEX, WEIGHT_LONG, WEIGHT_SHORT

from .letters import (
    GHUNNA_MARK,
    JAZM,
    KHARI_ZABAR,
    KHARI_ZER,
    LAM,
    NOON,
    PESH,
    SHADD,
    SHORT_VOWEL_MARKS,
    ULTA_PESH,
    ZER,
    with_plain_alif,
)
from .spelling import Kind, Sound, sounds_of, spelling_readings
from .syllables import Letter, Weights, parse_letters

S: Final = WEIGHT_SHORT
L: Final = WEIGHT_LONG

_LONG_MARKS: Final = frozenset({KHARI_ZER, ULTA_PESH})  # long vowels without a letter
_BINDING: Final = frozenset({SHADD, JAZM, GHUNNA_MARK}) | _LONG_MARKS
_TELLING: Final = SHORT_VOWEL_MARKS | _BINDING
_VOWEL_LETTERS: Final = frozenset("اآیے")
_OWN_VOWEL: Final = {"و": frozenset({PESH}), "ی": frozenset({ZER})}
_MOST_GLIDES: Final = 4
# No word on record or in the corpus has more than 18.  Their number doubles with every
# few letters, so a longer string is not read by its marks.
MOST_READINGS: Final = 64
_LONGEST_CLUSTER: Final = 6  # beyond it the marks are not worth unravelling


def has_telling_marks(word: str) -> bool:
    """Whether :func:`constrain` could change anything."""
    return not _TELLING.isdisjoint(word)


def constrain(
    word: str,
    readings: tuple[Weights, ...],
    spellings: Sequence[str] = (),
    on_record: bool = True,
) -> tuple[Weights, ...]:
    """``readings`` of ``word`` as its marks allow them, the likeliest first.

    ``spellings`` are the marked forms the dictionary has of the same letters.  Only
    for a word ``on_record`` is a tashdid taken to be one letter off: of another
    there is nothing to say where it belongs.
    """
    letters = _inner(word)
    if not any(marks & _TELLING for _, marks in letters):
        return readings
    written = [c for c, _ in letters]
    plain = [with_plain_alif(c) for c in written]
    agreeing: list[Weights] = []
    doubtful: list[Weights] = []  # only a short vowel speaks against these
    clashes: list[frozenset[str]] = []
    for spelling in spellings:
        known = _inner(spelling)
        if [c for c, _ in known] not in (written, plain):
            continue
        clash = _clash(letters, known)
        clashes.append(clash)
        if not clash & _BINDING:
            (doubtful if clash else agreeing).extend(_possible(known))
    if clashes and not any(clashes):
        return readings
    literal = _open_readings(letters)
    if not literal:
        return readings
    lead = _fitting(readings, agreeing) or _fitting(readings, _possible(letters))
    if not lead and on_record:
        lead = _fitting(readings, [r for moved in _moved(letters) for r in _possible(moved)])
    if not lead:
        lead = _fitting(spelling_readings(word), literal) + literal
    binding = any(marks & _BINDING for _, marks in letters)
    rest = _fitting(readings, doubtful) if binding else readings
    return tuple(dict.fromkeys((*lead, *rest)))


def _fitting(readings: Sequence[Weights], allowed: Sequence[Weights]) -> tuple[Weights, ...]:
    return tuple(r for r in readings if any(fits(r, a) for a in allowed))


def fits(a: Weights, b: Weights) -> bool:
    return len(a) == len(b) and all(
        x == y or WEIGHT_FLEX in (x, y) for x, y in zip(a, b, strict=True)
    )


def _inner(word: str) -> tuple[Letter, ...]:
    """The letters with the marks that say something of the weights.

    Not those of the last letter: a mark there is an izafat or a case ending, and a
    tashdid there is heard only before a vowel.  Nor the tashdid on the second lam
    of اللّٰہ, nor the pesh or zer before a waw or ye with no vowel after it: خُود
    and ہُوئے are printed so whether the vowel is long or not.
    """
    letters = parse_letters(word)
    found: list[Letter] = []
    for i, (letter, marks) in enumerate(letters):
        if i == len(letters) - 1:
            marks &= _LONG_MARKS
        elif i and letter == LAM == letters[i - 1][0]:
            marks -= {SHADD}
        if i + 1 < len(letters) and not letters[i + 1][1]:
            after = letters[i + 2][0] if i + 2 < len(letters) else ""
            if after not in _VOWEL_LETTERS or not after:
                marks -= _OWN_VOWEL.get(letters[i + 1][0], frozenset())
        found.append((letter, marks))
    return tuple(found)


def _moved(letters: Sequence[Letter]) -> Iterator[tuple[Letter, ...]]:
    """The word with one tashdid a letter earlier or later."""
    for i, (letter, marks) in enumerate(letters):
        for to in (i - 1, i + 1) if SHADD in marks else ():
            if 0 < to < len(letters) - 1:  # on the last it is not heard
                moved = list(letters)
                moved[i] = (letter, marks - {SHADD})
                moved[to] = (letters[to][0], letters[to][1] | {SHADD})
                yield tuple(moved)


def _clash(written: Sequence[Letter], known: Sequence[Letter]) -> frozenset[str]:
    """The written marks that contradict a spelling on record."""
    found: set[str] = set()
    for i, ((_, marks), (_, other)) in enumerate(zip(written, known, strict=True)):
        vowel, known_vowel = marks & SHORT_VOWEL_MARKS, other & SHORT_VOWEL_MARKS
        if vowel and (JAZM in other or (known_vowel and known_vowel != vowel)):
            found |= vowel
        if JAZM in marks and known_vowel:
            found.add(JAZM)
        if SHADD in marks and not any(SHADD in m for _, m in known[max(i - 1, 0) : i + 2]):
            found.add(SHADD)
        found |= marks & (_LONG_MARKS | {GHUNNA_MARK}) - other
    return frozenset(found)


def marked_readings(word: str) -> tuple[Weights, ...]:
    """Every way to read the word that its marks leave open; none if they are too
    many.  A consonant without a mark may or may not carry a short vowel."""
    return _open_readings(parse_letters(word))


def _open_readings(word: Sequence[Letter], glides: bool = False) -> tuple[Weights, ...]:
    letters = [x for x in word if GHUNNA_MARK not in x[1]]
    nasal = [x for i, x in enumerate(letters) if not _may_be_nasal(letters, i)]
    found: dict[Weights, None] = {}
    for each in (nasal, letters):
        for sounds in _as_consonants(sounds_of(each)) if glides else (sounds_of(each),):
            found.update(dict.fromkeys(_whole(sounds)))
    return tuple(found)


def _possible(letters: Sequence[Letter]) -> tuple[Weights, ...]:
    """As :func:`_open_readings`, and with each waw and ye that could be a consonant
    (میسر, تربیت) as either."""
    return _open_readings(letters, glides=True)


def _as_consonants(sounds: Sequence[Sound]) -> Iterator[Sequence[Sound]]:
    either = [
        i
        for i, s in enumerate(sounds)
        if 0 < i < len(sounds) - 1
        and s.kind is Kind.VOWEL
        and s.letter in _OWN_VOWEL
        and not sounds[i - 1].marks & _OWN_VOWEL[s.letter]
    ][:_MOST_GLIDES]
    for chosen in product((False, True), repeat=len(either)):
        turned = {i for i, yes in zip(either, chosen, strict=True) if yes}
        yield [replace(s, kind=Kind.CONSONANT) if i in turned else s for i, s in enumerate(sounds)]


def _may_be_nasal(letters: Sequence[Letter], i: int) -> bool:
    letter, marks = letters[i]
    if letter != NOON or marks - {JAZM} or not 0 < i < len(letters) - 1:
        return False
    return letters[i + 1][0] not in _VOWEL_LETTERS


def _whole(sounds: Sequence[Sound]) -> Iterator[Weights]:
    parts: list[tuple[Weights, ...]] = [((),)]
    cluster: list[Sound] = []
    after_vowel = False
    for i, sound in enumerate(sounds):
        spoken_he = sound.kind is Kind.SILENT_HE and KHARI_ZABAR in sounds[i - 1].marks
        if sound.kind is Kind.CONSONANT or spoken_he:  # the he of اِلٰہ
            cluster.append(sound)
            continue
        opener = cluster[-1:]
        doubled = bool(opener) and SHADD in opener[0].marks
        parts.append(_cuts(cluster[:-1], after_vowel, doubled, False))
        parts.append(((WEIGHT_FLEX if i == len(sounds) - 1 else L,),))
        cluster, after_vowel = [], True
    parts.append(_cuts(cluster, after_vowel, False, True))
    if prod(map(len, parts)) > MOST_READINGS:
        return iter(())
    readings: list[Weights] = [()]
    for part in parts:
        readings = [(*head, *tail) for head in readings for tail in part]
    return iter(r for r in readings if r)


def _cuts(
    cluster: Sequence[Sound], after_vowel: bool, before_doubled: bool, ends_word: bool
) -> tuple[Weights, ...]:
    """The syllables of consonants between two long vowels, however the marks leave
    them open.  ``before_doubled``: the consonant after them is doubled, and closes
    their last syllable."""
    if len(cluster) > _LONGEST_CLUSTER:
        return ()
    found: dict[Weights, None] = {}

    def walk(i: int, weights: Weights, is_open: bool, sakin: int) -> None:
        # ``sakin``: consonants without a vowel since the last vowel
        if i == len(cluster):
            if not before_doubled:
                found[weights] = None
            elif is_open:
                found[(*weights[:-1], L)] = None
            elif not cluster:  # after a long vowel it may count: maa-da or maad-da
                found[weights] = None
                if after_vowel:
                    found[(*weights, S)] = None
            return
        marks = cluster[i].marks
        last = ends_word and i == len(cluster) - 1
        doubled = SHADD in marks and not last
        if marks & _LONG_MARKS or KHARI_ZABAR in marks:
            walk(i + 1, (*weights, L), False, 0)
            return
        if not marks & {JAZM} and not (last and (i > 0 or after_vowel)):
            head = (*weights[:-1], L) if doubled and is_open else weights
            walk(i + 1, (*head, S), True, 0)
        if (marks & SHORT_VOWEL_MARKS and not last) or doubled:
            return  # it has a vowel of its own
        if is_open:
            walk(i + 1, (*weights[:-1], L), False, 1)
        elif sakin == 0 and (after_vowel or weights):
            walk(i + 1, (*weights, S), False, 1)
        elif sakin == 1:
            on_long = after_vowel and all(not c.short_vowel for c in cluster[:i])
            if on_long:  # the te of دوست is not counted
                walk(i + 1, weights, False, 2)
            if not (on_long and last):
                walk(i + 1, (*weights, S), False, 2)

    walk(0, (), False, 0)
    return tuple(found)
