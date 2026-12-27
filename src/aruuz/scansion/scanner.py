"""WordScanner port: one compiled reading per word."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from dataclasses import replace
from itertools import chain, pairwise, product
from math import prod
from typing import Final

from aruuz.core import (
    WEIGHT_FLEX,
    WEIGHT_LONG,
    WEIGHT_SHORT,
    Lexicon,
    NormalizedLine,
    ReadingSource,
    WordReading,
)

from .article import ARTICLE, ArticleRules, head_readings
from .indic import Indic
from .letters import (
    ALIF,
    ALIF_MADD,
    HE,
    KHARI_ZABAR,
    SHADD,
    VOWELS_AND_HE,
    cut_after,
    final_marks,
    strip_marks,
)
from .marks import MOST_READINGS, constrain, has_telling_marks
from .normalizer import surface_of
from .persian import Persian
from .spelling import medial_ghunna, spelling_readings
from .syllables import Weights, opens_syllable, parse_letters

# A long unknown word may be two known ones written together.  Counted over the
# lexicon, such a cut beats the spelling rules only if both halves are long.
_SHORTEST_COMPOUND: Final = 6
_SHORTEST_PART: Final = 2
_SURE_PART: Final = 4
_HAMZA_YE: Final = "ئے"
_YE_ENDING: Final = "یے"
_YE_WITH_HAMZA: Final = ("یئے", "ئیے")  # چاہیئے and چاہئیے for چاہیے
_SHORTEST_JOINED: Final = 3
_TWO_HE: Final = HE + HE
_WAW: Final = "و"
_IYAT: Final = "یت"
_HAMZA: Final = "ء"
_VOWEL_LETTERS: Final = frozenset("اآویے")
_NO: Final = "لا"  # the Arabic one: لاالٰہ
_SAR_O: Final[Weights] = (WEIGHT_SHORT, WEIGHT_FLEX)
_HALF_SPACE: Final = "\u200c"

Spellings = Callable[[str], tuple[str, ...]]  # the marked forms of a word on record


class UrduWordScanner:
    """Lexicon, then compound split, then spelling rules (LEGACY_SPEC §7).

    A word that begins with the Arabic article is read as a compound of two
    parts, its article and its stem, also when the lexicon has it whole.  An
    unknown word with a half-space is read by its parts.  Marks that a word is
    written with rule out the readings that contradict them.
    """

    def __init__(
        self,
        article: ArticleRules | None = None,
        spellings: Spellings | None = None,
        persian: Persian | None = None,
        indic: Indic | None = None,
    ) -> None:
        self._persian = persian
        self._indic = indic
        self._article = article
        self._spellings = spellings

    def read(self, line: NormalizedLine, lexicon: Lexicon) -> tuple[WordReading, ...]:
        found: list[WordReading] = []
        last = len(line.words) - 1
        for i, word in enumerate(line.words):
            parts = line.raw[word.span.start : word.span.end].split(_HALF_SPACE)
            by_parts = self._by_parts(i, parts, lexicon) if len(parts) > 1 else None
            reading = by_parts or self._read(i, word.surface, lexicon)
            following = line.words[i + 1].surface if i < last else ""
            if self._persian and self._persian.is_sar_o(word.surface, following):
                reading = _reading(i, (_SAR_O,), ReadingSource.COMPOUND_SPLIT)
            found.append(self._with_ending(reading, word.surface, following))
        return tuple(found)

    def _with_ending(self, reading: WordReading, word: str, following: str) -> WordReading:
        """A word of those whose last short vowel may be heard, also with it, unless
        that leads into an article."""
        heard = self._persian.rules.heard_at_end if self._persian else frozenset[str]()
        if word not in heard or following.startswith(ARTICLE):
            return reading
        doubled = SHADD in final_marks(word) or (
            self._article is not None and strip_marks(word) in self._article.doubled_final
        )
        known = (reading.weights, *reading.alternatives)
        longer = [(*r, WEIGHT_FLEX) if doubled else opens_syllable(r) for r in known]
        return replace(reading, alternatives=tuple(dict.fromkeys((*known, *longer)))[1:])

    def _by_parts(self, index: int, raw: list[str], lexicon: Lexicon) -> WordReading | None:
        """A compound cut by half-spaces; ``None`` if it is a word on record or an
        Arabic one with its article, or not cut into words at all."""
        parts = [part for part in map(surface_of, raw) if part]
        word = "".join(parts)
        if len(parts) < 2 or lexicon.lookup(word) is not None:
            return None
        if self._article and self._article.one_token(word, lexicon):
            return None
        each = [self._read(index, part, lexicon) for part in parts]
        choices = [(r.weights, *r.alternatives) for r in each]
        whole = [tuple(chain(*choice)) for choice in _combined(choices)]
        whole += [tuple(chain(*choice)) for choice in _combined(_with_wisal(parts, choices))]
        return _reading(index, tuple(dict.fromkeys(whole)), ReadingSource.HALF_SPACE)

    def _known_parts(self, word: str, lexicon: Lexicon) -> tuple[str, ...]:
        """The parts of a word that can only be a compound: خود|گیر, لا|الٰہ."""
        if self._persian and all(parts := self._persian.beside_silent_waw(word)):
            return parts
        head, rest = cut_after(word, len(_NO))
        if strip_marks(head) == _NO and rest[:1] == ALIF and lexicon.lookup(strip_marks(rest)):
            return head, rest
        return ()

    def _allowed(
        self, index: int, word: str, readings: tuple[Weights, ...], source: ReadingSource
    ) -> WordReading:
        """The readings that the marks of the word leave."""
        if not has_telling_marks(word):
            return _reading(index, readings, source)
        known = self._spellings(word) if self._spellings else ()
        on_record = source is ReadingSource.LEXICON
        allowed = constrain(word, readings, known, on_record)
        if on_record and allowed[0] != readings[0]:
            source = ReadingSource.MARKS
        return _reading(index, allowed, source)

    def _from_roots(
        self, word: str, lexicon: Lexicon, guessed: tuple[Weights, ...]
    ) -> tuple[Weights, ...]:
        """The readings of an unknown word as a form of a Persian or an Indic one.  A
        declared form replaces the guess.  Behind a derived one it stays, as a word may
        only look like a form of another; one by a less certain affix goes behind it."""
        origins = [origin for origin in (self._persian, self._indic) if origin]
        for origin in origins:
            if declared := origin.forms.get(word):
                return declared
        for origin in origins:
            if derived := origin.derived(word, lexicon):
                return tuple(dict.fromkeys((derived, *guessed)))
        for origin in origins:
            if supposed := origin.supposed(word, lexicon):
                return tuple(dict.fromkeys((*guessed, supposed)))
        return guessed

    def _read(self, index: int, surface: str, lexicon: Lexicon) -> WordReading:
        if self._article and (parts := self._article.readings(surface, lexicon)):
            return _reading(index, parts, ReadingSource.COMPOUND_SPLIT)
        entry = lexicon.lookup(surface)
        if entry is not None and not (self._article and self._article.is_marked_compound(surface)):
            readings = _with_iyat(surface, _less_final_hamza(surface, entry.readings))
            return self._allowed(index, surface, readings, ReadingSource.LEXICON)
        if self._article and (parts := self._article.one_token(surface, lexicon)):
            return _reading(index, parts, ReadingSource.COMPOUND_SPLIT)
        if entry is not None:
            readings = _less_final_hamza(surface, entry.readings)
            return self._allowed(index, surface, readings, ReadingSource.LEXICON)
        if feminine := head_readings(strip_marks(surface), lexicon):  # کعبۃ
            return _reading(index, feminine, ReadingSource.LEXICON)
        if spoken := _without_final_hamza(surface):
            return self._read(index, spoken, lexicon)
        if izafat := _hamza_izafat(surface, lexicon):
            return self._allowed(index, surface, izafat, ReadingSource.IZAFAT_FORM)
        if modern := _bare_ye(strip_marks(surface), lexicon):
            return self._allowed(index, surface, modern, ReadingSource.OLD_SPELLING)
        if usual := _usual_spelling(surface):
            return replace(self._read(index, usual, lexicon), source=ReadingSource.OLD_SPELLING)
        if sounded := _two_he(strip_marks(surface), lexicon):
            return self._allowed(index, surface, sounded, ReadingSource.OLD_SPELLING)
        if abstract := _iyat(surface, lexicon):
            return self._allowed(index, surface, abstract, ReadingSource.COMPOUND_SPLIT)
        if self._persian and (rest := self._persian.after_contraction(surface)):
            read = self._read(index, rest, lexicon)
            return replace(read, source=ReadingSource.COMPOUND_SPLIT)
        if known := self._known_parts(surface, lexicon):
            each = [self._read(index, part, lexicon) for part in known]
            choices = _combined([(r.weights, *r.alternatives) for r in each])
            whole = dict.fromkeys(tuple(chain(*choice)) for choice in choices)
            return _reading(index, tuple(whole), ReadingSource.COMPOUND_SPLIT)
        # The marks choose among the readings of the bare letters as well.
        both = (*spelling_readings(surface), *spelling_readings(strip_marks(surface)))
        spelled = tuple(dict.fromkeys(both))
        if spelled:
            spelled = self._from_roots(strip_marks(surface), lexicon, spelled)
        nasal = medial_ghunna(surface)
        if nasal:
            spelled = tuple(dict.fromkeys((*spelled, nasal[0])))
        joined, sure = _split(strip_marks(surface), lexicon)
        if joined and sure:
            # The cut is a guess, so the plain spelling stays available.
            readings = tuple(dict.fromkeys((*joined, *spelled)))
            return self._allowed(index, surface, readings, ReadingSource.COMPOUND_SPLIT)
        if spelled:
            readings = tuple(dict.fromkeys((spelled[0], *joined, *spelled[1:])))
            return self._allowed(index, surface, readings, ReadingSource.HEURISTIC)
        # Digits and Latin carry no Urdu weight; one flexible syllable keeps
        # the word visible without deciding anything about it.
        return _reading(index, ((WEIGHT_FLEX,),), ReadingSource.HEURISTIC)


def _combined(parts: Sequence[tuple[Weights, ...]]) -> Iterable[Sequence[Weights]]:
    """One reading of each part, in every way; of a word of very many parts, the usual
    ones, and then each other reading of a single part."""
    if prod(map(len, parts)) <= MOST_READINGS:
        return product(*parts)
    usual = [part[0] for part in parts]
    others = (
        [*usual[:i], other, *usual[i + 1 :]] for i, part in enumerate(parts) for other in part[1:]
    )
    return chain([usual], others)


def _reading(index: int, readings: tuple[Weights, ...], source: ReadingSource) -> WordReading:
    return WordReading(index, readings[0], source, readings[1:])


def _without_final_hamza(word: str) -> str:
    """اعضاء as it is said; empty if the word has no such hamza, or an izafat on it."""
    return word.removesuffix(_HAMZA) if word.endswith(ALIF + _HAMZA) else ""


def _less_final_hamza(word: str, readings: tuple[Weights, ...]) -> tuple[Weights, ...]:
    """The dictionary counts the hamza of بناء; without an izafat it is silent."""
    if not _without_final_hamza(word):
        return readings
    spoken = (r[:-1] if len(r) > 1 and r[-1] == WEIGHT_SHORT else r for r in readings)
    return tuple(dict.fromkeys(spoken))


def _is_iyat(word: str) -> bool:
    """An abstract noun like کیفیت; not شکایت, nor نیت, whose ye is always double."""
    stem = strip_marks(word).removesuffix(_IYAT)
    return stem != strip_marks(word) and len(stem) > 2 and stem[-1] not in _VOWEL_LETTERS


def _with_iyat(word: str, readings: tuple[Weights, ...]) -> tuple[Weights, ...]:
    """قومیت is said qau-miy-yat and qau-mi-yat; the dictionary may have only the first."""
    if not _is_iyat(word) or SHADD in word:
        return readings
    double = (WEIGHT_LONG, WEIGHT_LONG)
    light = [(*r[:-2], WEIGHT_SHORT, WEIGHT_LONG) for r in readings if r[-2:] == double]
    return tuple(dict.fromkeys((*readings, *light)))


def _iyat(word: str, lexicon: Lexicon) -> tuple[Weights, ...]:
    """Both readings of an unknown abstract noun, from the word it is made of."""
    entry = lexicon.lookup(strip_marks(word).removesuffix(_IYAT)) if _is_iyat(word) else None
    if entry is None:
        return ()
    stems = [opens_syllable(r)[:-1] for r in entry.readings]
    ends = [(WEIGHT_LONG, WEIGHT_LONG), (WEIGHT_SHORT, WEIGHT_LONG)][: 1 if SHADD in word else 2]
    return tuple(dict.fromkeys((*stem, *end) for end in ends for stem in stems))


def _usual_spelling(word: str) -> str:
    """چاہیئے and چاہئیے as چاہیے; not جائیے, whose hamza parts two vowels."""
    bare = strip_marks(word)
    stem = bare[: -len(_YE_ENDING) - 1]
    if bare.endswith(_YE_WITH_HAMZA) and stem and stem[-1] not in {*_VOWEL_LETTERS, ALIF_MADD}:
        return stem + _YE_ENDING
    return ""


def _two_he(word: str, lexicon: Lexicon) -> tuple[Weights, ...]:
    """شہہ for شہ, and بہہ like کہہ: the second ہ only says that the first is sounded.
    In جلوہ گہہ ناز it stands for the izafat, so a noun has that reading too."""
    if not word.endswith(_TWO_HE):
        return ()
    single = word.removesuffix(HE)
    entry = lexicon.lookup(single)
    readings = entry.readings if entry else ()
    # Not of بہہ, a verb: the dictionary has only the preposition بہ, which is short.
    long = (r for r in readings if r[-1] == WEIGHT_LONG or len(r) > 1)
    izafat = tuple((*r[:-1], WEIGHT_SHORT, WEIGHT_FLEX) for r in long)
    return (*(((WEIGHT_LONG,),) if len(single) == 2 else readings), *izafat)


def _with_wisal(
    parts: Sequence[str], readings: Sequence[tuple[Weights, ...]]
) -> list[tuple[Weights, ...]]:
    """The parts of a compound where each alif takes the consonant before it, as it
    may between two words: پرافشاں is par-af-shaaN or pa-raf-shaaN.  An article has
    its own rules (اسداللّٰہی)."""
    found = list(readings)
    for i, (part, following) in enumerate(pairwise(map(strip_marks, parts))):
        if following[:1] not in (ALIF, ALIF_MADD) or following.startswith(ARTICLE):
            continue
        if len(following) < _SHORTEST_JOINED:  # the plural کرامات is not کرام ات
            continue
        if part[-1:] in VOWELS_AND_HE:
            continue
        found[i] = tuple(
            (*r[:-1], WEIGHT_SHORT) if r[-1] == WEIGHT_LONG else r[:-1] if len(r) > 1 else r
            for r in readings[i]
        )
    return found


def _bare_ye(word: str, lexicon: Lexicon) -> tuple[Weights, ...]:
    """Older prints leave the hamza of ئے out: صداے, بوے, and میء for مئے.

    Not after a vowel and waw, where Urdu verbs have their own ending (جاوے).
    """
    if word.endswith("یء"):
        entry = lexicon.lookup(word[:-2] + _HAMZA_YE)
        return entry.readings if entry else ()
    if word[-1:] != "ے" or word[-2:-1] not in (ALIF, _WAW) or len(word) < 3:
        return ()
    if word[-2] == _WAW and word[-3] in _VOWEL_LETTERS:
        return ()
    full = word[:-1] + _HAMZA_YE
    entry = lexicon.lookup(full)
    found = entry.readings if entry else ()
    found = found or _hamza_izafat(full, lexicon) or spelling_readings(full)
    as_written = spelling_readings(word)
    # کہوے is an Urdu verb; the meter tells it from the Persian بوے
    both = (*as_written, *found) if word[-2] == _WAW else (*found, *as_written)
    return tuple(dict.fromkeys(both))


def _hamza_izafat(marked: str, lexicon: Lexicon) -> tuple[Weights, ...]:
    """Readings of a known word in alif or waw with ئے after it (تمنائے).

    A final waw may shorten before it, as any final vowel may (پہلوئے).
    """
    word = strip_marks(marked)
    stem = word.removesuffix(_HAMZA_YE)
    if marked.endswith(KHARI_ZABAR + _HAMZA_YE):  # دعوٰئے: the alif of دعویٰ
        entry = lexicon.lookup(stem + "ی")
        return tuple((*r[:-1], WEIGHT_LONG, WEIGHT_FLEX) for r in entry.readings) if entry else ()
    if stem == word or stem[-1:] not in (ALIF, _WAW):
        return ()
    entry = lexicon.lookup(stem)
    heads = [r[:-1] for r in entry.readings] if entry else []
    ends = [WEIGHT_LONG] if stem[-1] == ALIF else [WEIGHT_LONG, WEIGHT_SHORT]
    return tuple(dict.fromkeys((*head, end, WEIGHT_FLEX) for end in ends for head in heads))


def _split(word: str, lexicon: Lexicon) -> tuple[tuple[Weights, ...], bool]:
    """Readings of the first cut where both halves are dictionary words, and
    whether the halves are long enough to trust it over the spelling."""
    if len(parse_letters(word)) < _SHORTEST_COMPOUND:
        return (), False
    for cut in range(_SHORTEST_PART, len(word) - _SHORTEST_PART + 1):
        head, tail = lexicon.lookup(word[:cut]), lexicon.lookup(word[cut:])
        if head is not None and tail is not None:
            both = (head.readings, tail.readings)
            joined = _with_wisal((word[:cut], word[cut:]), both)
            readings = dict.fromkeys(
                h + t for heads, tails in (both, joined) for h in heads for t in tails
            )
            sure = min(len(parse_letters(word[:cut])), len(parse_letters(word[cut:])))
            return tuple(readings), sure >= _SURE_PART
    return (), False
