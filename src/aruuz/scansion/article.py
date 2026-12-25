"""The Arabic article ال after another word: دارالسلام, روح الامیں.

Its alif falls and its lam (or the doubled sun letter) closes the syllable
before it, so moon and sun letters weigh the same.  Everything here is a pure
function of the words; which words carry the article and which only begin like
it (الفاظ) is declared in ``data/licenses.yaml``.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Final

from pydantic import BaseModel, ConfigDict

from aruuz.core import WEIGHT_LONG, WEIGHT_SHORT, Lexicon

from .letters import SHADD, cut_after, final_marks, strip_marks
from .spelling import spelling_readings
from .syllables import Weights, parse_letters

ARTICLE: Final = "ال"
_TA_MARBUTA: Final = "ۃ"
_OPEN_VOWELS: Final = frozenset("اآویےؤ")
_NOT_ARABIC: Final = frozenset("پچگژٹڈڑھںۓ")
_SHORTEST: Final = 4  # letters of a word with the article
_SHORTEST_STEM: Final = 3  # counted letters after ال inside a word (not وال|وں)

S: Final = WEIGHT_SHORT
L: Final = WEIGHT_LONG


class ArticleRules(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    # بالفرض, والشمس: one letter that is a word of its own
    prepositions: frozenset[str]
    # dictionary words that do carry the article (الموت)
    with_article: frozenset[str]
    # words missing from the dictionary that do not (البتہ)
    without_article: frozenset[str] = frozenset()
    # Urdu words, after which an Arabic phrase starts anew (اب اللہ)
    not_after: frozenset[str] = frozenset()
    # articles that make a compound even of a word the dictionary has (عبداللہ)
    always_joined: frozenset[str] = frozenset()
    # words whose last consonant is doubled though it is not written (رب, حق)
    doubled_final: frozenset[str] = frozenset()

    def readings(self, word: str, lexicon: Lexicon) -> tuple[Weights, ...]:
        """Weights of a word that begins with the article, as said on its own
        (as-sa-nam); without the first syllable they are those of its stem.
        Empty if the word does not carry the article."""
        bare = strip_marks(word)
        if not bare.startswith(ARTICLE) or len(bare) < _SHORTEST or bare in self.without_article:
            return ()
        whole = lexicon.lookup(bare)
        if whole is not None and bare not in self.with_article:
            return ()
        stems = [(L, *stem) for stem in _known(bare[len(ARTICLE) :], lexicon)]
        return tuple(dict.fromkeys((*(whole.readings if whole else ()), *stems)))

    def one_token(self, word: str, lexicon: Lexicon) -> tuple[Weights, ...]:
        """Readings of an unknown word with the article inside it."""
        bare = strip_marks(word)
        at = bare.find(ARTICLE, 1)
        while at > 0:
            head, tail = bare[:at], bare[at:]
            stem = tail[len(ARTICLE) :]
            if len(parse_letters(stem)) >= _SHORTEST_STEM or tail in self.always_joined:
                heads = ((S,),) if head in self.prepositions else head_readings(head, lexicon)
                if not heads and tail in self.always_joined and len(head) >= _SHORTEST_STEM:
                    heads = spelling_readings(head)[:1]  # استغفراللہ
                if len(head) == 1 and head not in self.prepositions:
                    heads = ()
                # Nothing but an article follows ۃ, so what is after it need not be known.
                marked = cut_after(word, at + len(ARTICLE))[1]
                sure = head.endswith(_TA_MARBUTA)
                after_ta = [(L, *r) for r in spelling_readings(marked)] if sure else []
                found = dict.fromkeys(
                    self.join(head, h) + t[1:]
                    for t in self.readings(tail, lexicon) or after_ta
                    for h in heads
                )
                if found:
                    return tuple(found)
            at = bare.find(ARTICLE, at + 1)
        return ()

    def is_marked_compound(self, word: str) -> bool:
        """Whether to weigh a dictionary word by its parts all the same."""
        bare = strip_marks(word)
        return any(bare.endswith(tail) and bare != tail for tail in self.always_joined)

    def can_join(self, word: str) -> bool:
        """An Urdu word does not take the article into its last syllable."""
        return _NOT_ARABIC.isdisjoint(word) and strip_marks(word) not in self.not_after

    def join(self, word: str, weights: Weights) -> Weights:
        """``weights`` of ``word`` once the article has closed its last syllable."""
        bare = strip_marks(word)
        if weights[-1] == S:  # دار: the last consonant gets its vowel
            return (*weights[:-1], L)
        if bare in self.doubled_final or SHADD in final_marks(word):
            return (*weights[:-1], L, L)
        if bare[-1] in _OPEN_VOWELS:  # فی: the vowel shortens
            return (*weights[:-1], L)
        return (*weights[:-1], S, L)  # ملک, کعبۃ: it opens a syllable


def head_readings(word: str, lexicon: Lexicon) -> tuple[Weights, ...]:
    """Dictionary readings of a word; one in ۃ may be listed with ہ or ت."""
    entry = lexicon.lookup(word)
    if entry is not None:
        return entry.readings
    if not word.endswith(_TA_MARBUTA):
        return ()
    stem = word[:-1]
    for last in "ہت":
        entry = lexicon.lookup(stem + last)
        if entry is not None:
            return entry.readings
    return spelling_readings(stem + "ت")


def _known(stem: str, lexicon: Lexicon) -> Iterator[Weights]:
    entry = lexicon.lookup(stem)
    if entry is not None:
        yield from entry.readings
        return
    # A poet's امیں is the dictionary's امین, whose noon then has no weight.
    if stem.endswith("ں") and (entry := lexicon.lookup(f"{stem[:-1]}ن")) is not None:
        yield from (r[:-1] if r[-1] == S else r for r in entry.readings)
