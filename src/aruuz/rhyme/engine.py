"""KafiyaMatcher port: radif, qafiya words, huruf-e-qafiya and faults."""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, replace

from aruuz.core import (
    WEIGHT_FLEX,
    WEIGHT_SHORT,
    KafiyaKind,
    KafiyaResult,
    Lexicon,
    NormalizedLine,
    QafiyaAnatomy,
    QafiyaFault,
    QafiyaFaultKind,
    QafiyaNote,
    QafiyaNoteKind,
    QafiyaWord,
)
from aruuz.scansion.letters import (
    IZAFAT_MARKS,
    JAZM,
    KHARI_ZABAR,
    SHORT_VOWEL_MARKS,
    final_marks,
    strip_marks,
)
from aruuz.scansion.spelling import marked_weights, spelling_readings

from .data import QafiyaData
from .profile import Before, Profile, Unit, is_long_vowel, profiles, units_of
from .radif import Ending, Word, find_radifs, split_ending, words_of
from .sauti import Judged, LineQafiya, MismatchKind, QafiyaPolicy, QafiyaStatus, judge
from .scheme import Form, rhyming_groups

Spellings = Callable[[str], tuple[str, ...]]

# Heads a diagnostic: another vowel before a sakin rawi (پر / کافر).  The poets
# allow it, so it is no fault (user ruling 2026-12-23).
TAWJIH = "sinad-e-tawjih"


@dataclass(frozen=True)
class RhymeGroup:
    """One set of rhyming lines; the result counts within ``lines``."""

    lines: tuple[int, ...]
    result: KafiyaResult


@dataclass(frozen=True)
class _Reading:
    """One way to pronounce a qafiya word."""

    units: tuple[Unit, ...]
    weights: tuple[int, ...]


@dataclass(frozen=True)
class _Found:
    line: int
    word: Word
    ending: Ending
    readings: tuple[_Reading, ...]


@dataclass(frozen=True)
class _Cut:
    """The rhyme of all words once ``ending`` is taken off."""

    ending: str
    reference: Profile
    profiles: tuple[Profile, ...]
    faults: tuple[QafiyaFaultKind | None, ...]
    tawjih: tuple[bool, ...]  # rhymes, but with another vowel before the rawi

    @property
    def agreeing(self) -> int:
        return self.faults.count(None)


@dataclass(frozen=True)
class _Examined:
    """A result, and what it rests on; no ``cut`` if the lines do not rhyme."""

    result: KafiyaResult
    found: Sequence[_Found]
    cut: _Cut | None


class UrduQafiyaEngine:
    """Stateless apart from the lexicon and the declared endings."""

    def __init__(self, lexicon: Lexicon, spellings: Spellings, data: QafiyaData) -> None:
        self._lexicon = lexicon
        self._spellings = spellings
        self._data = data

    # --- whole poems ----------------------------------------------------------

    def analyze_poem(
        self, lines: Sequence[NormalizedLine], form: Form = Form.GHAZAL
    ) -> tuple[RhymeGroup, ...]:
        has_matla = form is Form.GHAZAL and self._has_matla(lines)
        return tuple(
            RhymeGroup(group, self.analyze([lines[i] for i in group]))
            for group in rhyming_groups(len(lines), form, has_matla=has_matla)
            if len(group) > 1
        )

    def judge_poem(
        self,
        lines: Sequence[NormalizedLine],
        form: Form = Form.GHAZAL,
        policy: QafiyaPolicy = QafiyaPolicy.ALLOW_SAUTI,
    ) -> tuple[LineQafiya, ...]:
        """How each line that has to rhyme does so.

        Lines of a group without any common rhyme are left out: there is nothing to
        hold them against."""
        judged: list[LineQafiya] = []
        for group in self.analyze_poem(lines, form):
            for each in self.judge([lines[i] for i in group.lines], policy):
                judged.append(replace(each, line=group.lines[each.line]))
        return tuple(sorted(judged, key=lambda each: each.line))

    def _has_matla(self, lines: Sequence[NormalizedLine]) -> bool:
        """Whether the first line ends like the second lines."""
        if len(lines) < 2:
            return False
        # A single couplet shows its radif only in both of its lines.
        rhyming = lines[1::2] if len(lines) > 3 else lines[:2]
        radif = find_radifs([words_of(line) for line in rhyming], self._data.radif_share)[0]
        if radif:
            return split_ending(words_of(lines[0]), radif).word is not None
        together = self.analyze([lines[0], *lines[1::2]])
        if together.anatomy is None or any(f.line_b == 0 for f in together.faults):
            return False
        # Without a radif one shared letter may be chance: the vowel has to agree.
        vowels = [w.vowel for w in together.words]
        usual = Counter(v for v in vowels if v).most_common(1)
        is_free = together.kind is KafiyaKind.MUTLAQ or not vowels[0]
        return is_free or vowels[0] == usual[0][0]

    # --- one set of rhyming lines ----------------------------------------------

    def analyze(self, lines: Sequence[NormalizedLine]) -> KafiyaResult:
        return self._examine(lines).result

    def judge(
        self,
        lines: Sequence[NormalizedLine],
        policy: QafiyaPolicy = QafiyaPolicy.ALLOW_SAUTI,
    ) -> tuple[LineQafiya, ...]:
        """How each of the lines rhymes, by letter and by sound; empty if they do not."""
        examined = self._examine(lines)
        result, cut = examined.result, examined.cut
        if cut is None:
            return ()
        faults = {fault.line_b: fault for fault in reversed(result.faults)}
        judged = [
            Judged(
                word.line,
                word.surface,
                word.span,
                word.anatomy,
                profile,
                fault.kind if (fault := faults.get(word.line)) else None,
                fault.detail if fault else "",
            )
            for word, profile in zip(result.words, cut.profiles, strict=True)
        ]
        missing = (
            LineQafiya(
                note.line, QafiyaStatus.HARD_MISMATCH, mismatch=MismatchKind.RADIF_MISSING
            )
            for note in result.notes
            if note.kind is QafiyaNoteKind.RADIF_MISSING
        )
        found = judge(judged, cut.reference, cut.ending, self._data, policy)
        return tuple(sorted((*found, *missing), key=lambda each: each.line))

    def _examine(self, lines: Sequence[NormalizedLine]) -> _Examined:
        texts = [words_of(line) for line in lines]
        results = [
            self._analyze(texts, radif)
            for radif in find_radifs(texts, self._data.radif_share)
        ]
        # The longest radif, unless a shorter one makes a better rhyme: in
        # جا کریے, جا کریے, ادا کریے the first word is a repeated qafiya.
        return min(results, key=lambda each: self._problems(each.result))

    def _problems(self, result: KafiyaResult) -> int:
        """What speaks against the radif that a result rests on."""
        qafiyas = result.qafiyas
        if result.anatomy is None or len(set(qafiyas)) < 2:
            return len(qafiyas) + 1  # one word throughout belongs to the radif
        missing = sum(n.kind is QafiyaNoteKind.RADIF_MISSING for n in result.notes)
        most = max(map(qafiyas.count, qafiyas))
        same = most > 2 and most >= self._data.radif_share * len(qafiyas)
        return len(result.faults) + len(result.diagnostics) + missing + same

    def _analyze(self, texts: Sequence[Sequence[Word]], radif: tuple[str, ...]) -> _Examined:
        endings = [split_ending(text, radif) for text in texts]
        found = [
            _Found(i, e.word, e, self._readings(e.word))
            for i, e in enumerate(endings)
            if e.word is not None and units_of(e.word.surface)
        ]
        qafiyas = ["" for _ in texts]
        for f in found:
            qafiyas[f.line] = f.word.surface
        missing = tuple(
            QafiyaNote(QafiyaNoteKind.RADIF_MISSING, i) for i, e in enumerate(endings)
            if e.word is None and texts[i]
        )
        cut = self._cut(found) if len(found) > 1 else None
        if cut is None or (cut.agreeing < 2 and not _is_faulty_matla(cut)):
            return _Examined(self._without_qafiya(qafiyas, found, missing), found, None)

        # As the poet writes it, with its izafat.
        whole = next((texts[f.line] for f in found if not f.ending.inside), ())
        shown = " ".join(w.surface for w in whole[len(whole) - len(radif) :]) or " ".join(radif)
        faults = self._faults(found, cut)
        notes = (*missing, *self._notes(found, cut))
        anatomies = [_anatomy(p, cut.ending, shown) for p in cut.profiles]
        agreeing = [a for a, fault in zip(anatomies, cut.faults, strict=True) if fault is None]
        result = KafiyaResult(
            qafiyas=tuple(qafiyas),
            kind=self._kind(found, cut),
            anatomy=_shared(_anatomy(cut.reference, cut.ending, shown), agreeing),
            is_valid=not faults and not missing,
            diagnostics=_advice(found, cut),
            faults=faults,
            words=tuple(
                QafiyaWord(f.line, f.word.surface, f.word.span, f.ending.radif, a, p.vowel)
                for f, a, p in zip(found, anatomies, cut.profiles, strict=True)
            ),
            notes=notes,
        )
        return _Examined(result, found, cut)

    @staticmethod
    def _without_qafiya(
        qafiyas: list[str], found: Sequence[_Found], missing: tuple[QafiyaNote, ...]
    ) -> KafiyaResult:
        reason = "the lines do not rhyme" if len(found) > 1 else "fewer than two rhyming lines"
        return KafiyaResult(tuple(qafiyas), None, None, False, (reason,), notes=missing)

    def _readings(self, word: Word) -> tuple[_Reading, ...]:
        """How the word may be said: by the marks in the text, then the dictionary's."""
        bare = word.bare
        written = word.surface.rstrip("".join(IZAFAT_MARKS))
        units = units_of(written)
        if len(units) > 1 and units[-2].vowel:
            return (_Reading(units, marked_weights(written)),)
        if bare in self._data.marks:
            return tuple(_Reading(units_of(s), marked_weights(s)) for s in self._data.marks[bare])

        entry = self._lexicon.lookup(bare)
        weights = entry.readings if entry else ()
        known = [
            s
            for s in self._spellings(bare)
            if not SHORT_VOWEL_MARKS.isdisjoint(s)
            and _no_conflict(units, units_of(s))
            # marks that say something else belong to another word
            and any(_agree(marked_weights(s), w) or _agree_but_for_last(s, w) for w in weights)
        ]
        # طرف: a way to say it that is on record without its vowels
        unmarked = [
            _Reading(units, w)
            for w in weights
            if known
            and not any(_agree(marked_weights(s), w) or _agree_but_for_last(s, w) for s in known)
        ]
        if bare.endswith("ی"):  # تقویٰ is also said taq-vī
            known += [s.replace(KHARI_ZABAR, "") for s in known if KHARI_ZABAR in s]
        if len(known) == 1 and len(weights) == 1:
            longer = max(weights[0], marked_weights(known[0]), key=len)
            return (_Reading(units_of(known[0]), longer),)
        if known:
            return (*(_Reading(units_of(s), marked_weights(s)) for s in known), *unmarked)
        if weights:
            return tuple(_Reading(units, w) for w in weights)
        # Of an unknown word only a syllable with a long vowel is sure (دانگ).
        sure = len(units) > 2 and is_long_vowel(units, len(units) - 3)
        guess = spelling_readings(bare) if sure else ()
        return (_Reading(units, guess[0] if guess else ()),)

    # --- the rawi --------------------------------------------------------------

    def _cut(self, found: Sequence[_Found]) -> _Cut | None:
        """Take the longest ending off after which the words still rhyme."""
        words = [strip_marks(f.word.surface) for f in found]
        different = set(words)
        for ending in sorted(self._data.endings, key=len, reverse=True):
            if len(different) < 2 or not all(w.endswith(ending) for w in words):
                continue
            stems = [w.removesuffix(ending) for w in words]
            if not all(_can_stand(s) for s in stems):
                continue
            known = sum(self._lexicon.lookup(s) is not None for s in stems)
            if known < self._data.known_stems * len(stems):
                continue
            cut = self._compare(found, ending)
            if cut.faults[:2] == (None, None) and (
                cut.agreeing >= self._data.rhyming_stems * len(found)
            ):
                return cut
        return self._compare(found, "")

    def _compare(self, found: Sequence[_Found], ending: str) -> _Cut:
        choices = [tuple(dict.fromkeys(self._profiles(f, ending))) for f in found]

        def fault(p: Profile, reference: Profile) -> QafiyaFaultKind | None:
            return self._fault(p, reference, has_vasl=bool(ending))

        def tawjih(p: Profile, reference: Profile) -> bool:
            return not ending and _other_tawjih(p, reference)

        def agreeing(reference: Profile) -> tuple[int, int]:
            fits = [[p for p in ps if fault(p, reference) is None] for ps in choices]
            same = [any(not tawjih(p, reference) for p in ps) for ps in fits]
            return sum(map(bool, fits)), sum(same)

        # The rhyme is what most words share; a fully known word says most.
        reference = max(
            (p for ps in choices for p in ps),
            key=lambda p: (
                agreeing(p),
                bool(p.vowel) or p.before is Before.RIDF,
                p.before is not Before.UNKNOWN,
            ),
        )
        # Of the ways to say a word, the one that rhymes best (دَہْر, دَہَر).
        chosen = [
            min(ps, key=lambda p: (fault(p, reference) is not None, tawjih(p, reference)))
            for ps in choices
        ]
        faults = tuple(fault(p, reference) for p in chosen)
        return _Cut(
            ending,
            reference,
            tuple(chosen),
            faults,
            tuple(f is None and tawjih(p, reference) for p, f in zip(chosen, faults, strict=True)),
        )

    def _profiles(self, found: _Found, ending: str) -> Iterator[Profile]:
        if not ending:
            for r in found.readings:
                yield from profiles(r.units, r.weights, True)
            return
        # The stem's own entry says more than the word's: جانور in جانوروں.
        stem = found.word.bare.removesuffix(ending)
        if self._lexicon.lookup(stem) is not None and found.word.surface == found.word.bare:
            for r in self._readings(Word(stem, found.word.span)):
                yield from profiles(r.units, r.weights, True)
            return
        size = len(units_of(ending))
        for r in found.readings:
            yield from profiles(r.units[: len(r.units) - size], r.weights, False)

    def _fault(
        self, a: Profile, b: Profile, *, has_vasl: bool
    ) -> QafiyaFaultKind | None:
        sound = self._data.sound_of
        if sound(a.sound) != sound(b.sound):
            return QafiyaFaultKind.IKFA
        if Before.UNKNOWN in (a.before, b.before):
            if Before.RIDF in (a.before, b.before):
                return QafiyaFaultKind.SINAD
        elif self._before(a) != self._before(b) and not (
            # نظر is naz-ri once vasl follows: the vowel before the rawi may drop
            has_vasl and {a.before, b.before} == {Before.QAID, Before.SHORT_VOWEL}
        ):
            return QafiyaFaultKind.SINAD
        # The vowel before the ridf or the qaid (hazw).  The one before the rawi
        # itself is no fault: see TAWJIH.
        is_hazw = a.before is b.before and a.before in (Before.RIDF, Before.QAID)
        return QafiyaFaultKind.SINAD if is_hazw and _vowels_differ(a, b) else None

    def _before(self, p: Profile) -> tuple[Before, str, str, str]:
        sound = self._data.sound_of
        return p.before, p.ridf, sound(p.ridf_e_zaid), sound(p.qaid)

    # --- faults and notes -------------------------------------------------------

    def _faults(self, found: Sequence[_Found], cut: _Cut) -> tuple[QafiyaFault, ...]:
        first = cut.faults.index(None)
        faults = [
            QafiyaFault(
                kind,
                found[first].line,
                f.line,
                f"{found[first].word.surface} / {f.word.surface}",
            )
            for f, kind in zip(found, cut.faults, strict=True)
            if kind is not None
        ]
        # An izafat is often left unwritten, so only a stray one is a sign.
        carried = [_is_moving(f.word.surface) for f in found]
        if not cut.ending and 2 * sum(carried) < len(carried):
            model = found[carried.index(False)]
            faults += [
                QafiyaFault(
                    QafiyaFaultKind.GHULU,
                    model.line,
                    f.line,
                    f"{model.word.surface} / {f.word.surface}",
                )
                for f, c in zip(found, carried, strict=True)
                if c
            ]
        faults += self._iqwa(found, cut)
        if not cut.ending and not faults:
            faults += self._ita(found)
        return tuple(faults)

    @staticmethod
    def _iqwa(found: Sequence[_Found], cut: _Cut) -> list[QafiyaFault]:
        """Another vowel on a moving rawi (majra), where the text writes it."""
        after = len(units_of(cut.ending))
        marked = [(f, units_of(f.word.surface)[-1 - after].vowel) for f in found]
        marked = [(f, vowel) for f, vowel in marked if vowel]
        return [
            QafiyaFault(
                QafiyaFaultKind.IQWA,
                marked[0][0].line,
                f.line,
                f"{marked[0][0].word.surface} / {f.word.surface}",
            )
            for f, vowel in marked[1:]
            if vowel != marked[0][1]
        ]

    def _ita(self, found: Sequence[_Found]) -> list[QafiyaFault]:
        """A matla of two words that rhyme only by the suffix they share."""
        a, b = found[:2]
        if (a.line, b.line) != (0, 1) or a.word.bare == b.word.bare:
            return []
        ita = self._data.ita
        for suffixes, kind in (
            (ita.suffix, QafiyaFaultKind.ITA),
            (ita.plural, QafiyaFaultKind.SHAYGAN),
        ):
            for suffix in suffixes:
                stems = [w.word.bare.removesuffix(suffix) for w in (a, b)]
                if stems[0] == a.word.bare or stems[1] == b.word.bare:
                    continue
                # زن is stem enough for a plural; before a suffix so little is chance
                shortest = 2 if kind is QafiyaFaultKind.SHAYGAN else 3
                if not all(len(units_of(s)) >= shortest and self._lexicon.lookup(s) for s in stems):
                    continue
                if kind is QafiyaFaultKind.SHAYGAN and any(map(self._is_one_word, (a, b))):
                    continue
                if self._compare([a, b], suffix).agreeing < 2:
                    detail = f"{stems[0]} + {suffix} / {stems[1]} + {suffix}"
                    return [QafiyaFault(kind, 0, 1, detail)]
        return []

    def _is_one_word(self, found: _Found) -> bool:
        """انساں is in the dictionary as such; it is no plural of انس.

        Some plurals are there too: the dictionary says so of زنان, and what it
        does not say (مردان) or says of a root (ارکان) is declared.
        """
        bare = found.word.bare
        full = f"{bare[:-1]}ن" if bare.endswith("ں") else bare
        if full in self._data.ita.listed_plurals:
            return False
        entries = [e for w in (bare, full) if (e := self._lexicon.lookup(w)) is not None]
        if full.endswith("ان") and full not in self._data.ita.not_plural:
            return bool(entries) and not any(e.is_plural for e in entries)
        return bool(entries)

    def _notes(self, found: Sequence[_Found], cut: _Cut) -> list[QafiyaNote]:
        notes: list[QafiyaNote] = []
        seen: set[str] = set()
        for f, p, fault in zip(found, cut.profiles, cut.faults, strict=True):
            if f.ending.inside:
                notes.append(QafiyaNote(QafiyaNoteKind.MAMULA, f.line, f.word.surface))
            if fault is None and p.sound != cut.reference.sound:
                detail = f"{cut.reference.rawi} / {p.rawi}"
                notes.append(QafiyaNote(QafiyaNoteKind.SAME_SOUND, f.line, detail))
            if f.word.bare in seen:
                notes.append(QafiyaNote(QafiyaNoteKind.REPEATED, f.line, f.word.surface))
            seen.add(f.word.bare)
            decisive = p.before in (Before.SHORT_VOWEL, Before.UNKNOWN, Before.QAID)
            if decisive and not p.vowel and not cut.ending:
                notes.append(QafiyaNote(QafiyaNoteKind.VOWEL_UNKNOWN, f.line, f.word.surface))
        return notes

    @staticmethod
    def _kind(found: Sequence[_Found], cut: _Cut) -> KafiyaKind:
        if cut.ending:
            joined = (Unit(cut.reference.rawi), *units_of(cut.ending))
            moving = cut.reference.before is not Before.NOTHING and is_long_vowel(joined, 1)
        else:
            moving = 2 * sum(_is_moving(f.word.surface) for f in found) > len(found)
        return KafiyaKind.MUTLAQ if moving else KafiyaKind.MUQAYYAD


def _is_moving(surface: str) -> bool:
    """Whether the last letter carries a written vowel, as before an izafat."""
    return surface[-1:] in IZAFAT_MARKS or not SHORT_VOWEL_MARKS.isdisjoint(final_marks(surface))


def _vowels_differ(a: Profile, b: Profile) -> bool:
    return bool(a.vowel and b.vowel) and a.vowel != b.vowel


def _other_tawjih(a: Profile, b: Profile) -> bool:
    """Whether the vowels right before the rawi differ."""
    apart = (Before.RIDF, Before.QAID)
    return a.before not in apart and b.before not in apart and _vowels_differ(a, b)


def _advice(found: Sequence[_Found], cut: _Cut) -> tuple[str, ...]:
    if True not in cut.tawjih:
        return ()
    rows = list(zip(found, cut.faults, cut.tawjih, strict=True))
    model = next(f for f, fault, other in rows if fault is None and not other)
    return tuple(
        dict.fromkeys(
            f"{TAWJIH}: {model.word.surface} / {f.word.surface}" for f, _, other in rows if other
        )
    )


def _no_conflict(written: Sequence[Unit], known: Sequence[Unit]) -> bool:
    """A text may mark only some vowels (گُہر); the dictionary has to fit them."""
    pairs = zip(written, known, strict=False)
    return all(not a.vowel or not b.vowel or a.vowel == b.vowel for a, b in pairs)


def _agree(a: Sequence[int], b: Sequence[int]) -> bool:
    return len(a) == len(b) and all(
        x == y or WEIGHT_FLEX in (x, y) for x, y in zip(a, b, strict=True)
    )


def _agree_but_for_last(spelling: str, weights: Sequence[int]) -> bool:
    """فَرْہَنْگ is ==-, and == in the dictionary, which left out the last letter."""
    units, marked = units_of(spelling), marked_weights(spelling)
    if len(units) < 4 or JAZM not in units[-2].marks or abs(len(marked) - len(weights)) != 1:
        return False
    short, long = sorted((tuple(marked), tuple(weights)), key=len)
    return long[-1] == WEIGHT_SHORT and _agree(short, long[:-1])


def _is_faulty_matla(cut: _Cut) -> bool:
    """Two words that miss a rhyme by one thing only (کتاب / آپ)."""
    if len(cut.profiles) != 2:
        return False
    a, b = cut.profiles
    same_rest = (a.before, a.ridf, a.qaid) == (b.before, b.ridf, b.qaid)
    return QafiyaFaultKind.IKFA not in cut.faults or (
        same_rest and a.before in (Before.RIDF, Before.QAID)
    )


def _can_stand(stem: str) -> bool:
    return len(units_of(stem)) > 1 or stem == "آ"


def _anatomy(p: Profile, ending: str, radif: str) -> QafiyaAnatomy:
    after = [u.letter for u in units_of(ending)]
    after = [*after[:3], "".join(after[3:]), "", "", "", ""][:4]
    return QafiyaAnatomy(
        p.tasis, p.dakhil, p.ridf, p.ridf_e_zaid, p.qaid, p.rawi, *after, radif=radif
    )


def _shared(model: QafiyaAnatomy, others: Sequence[QafiyaAnatomy]) -> QafiyaAnatomy:
    """The letters that all words have; tasis and dakhil often differ."""

    def common(slot: str) -> str:
        value = getattr(model, slot)
        return value if all(getattr(o, slot) == value for o in others) else ""

    slots = ("tasis", "dakhil", "ridf", "ridf_e_zaid", "qaid", "vasl", "khuruj", "mazid", "nairah")
    return QafiyaAnatomy(rawi=model.rawi, radif=model.radif, **{s: common(s) for s in slots})
