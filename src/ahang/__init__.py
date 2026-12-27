"""Classical Perso-Urdu prosody (aruz) and rhyme (qafiya).

>>> import ahang
>>> engine = ahang.load()
>>> engine.scan("کون جیتا ہے تری زلف کے سر ہونے تک").dominant.meter.slug
'ramal_musamman_makhbun_mahzuf'

The parts themselves are in the package ``aruuz``.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from aruuz import __version__
from aruuz.adapters.bootstrap import (
    Form,
    LineQafiya,
    MismatchKind,
    QafiyaPolicy,
    QafiyaStatus,
    Review,
    Services,
    build_services,
    default_data_dir,
)
from aruuz.adapters.poems import PoemScan, review_text, scan_poem
from aruuz.adapters.rhymes import PoemQafiya, find_qafiya
from aruuz.core import Meter, ScanResult

__all__ = [
    "Ahang",
    "Form",
    "LineQafiya",
    "MismatchKind",
    "QafiyaPolicy",
    "QafiyaStatus",
    "__version__",
    "load",
]


@dataclass(frozen=True)
class Ahang:
    """The engines, ready to use.  Loading takes a moment, so load once."""

    services: Services

    def scan(self, line: str) -> ScanResult:
        """One misra: its meter, feet, licenses, and where it breaks if none fits."""
        return self.services.engine.scan(line, self.services.config)

    def poem(self, lines: Sequence[str]) -> PoemScan:
        """A poem, one misra per item: its meter, and which lines keep to it."""
        return scan_poem(self.services, lines)

    def qafiya(self, lines: Sequence[str], form: Form = Form.GHAZAL) -> PoemQafiya:
        """The radif, the qafiya and its letters, and any faults."""
        return find_qafiya(self.services.qafiya, lines, form)

    def qafiya_status(
        self,
        lines: Sequence[str],
        form: Form = Form.GHAZAL,
        policy: QafiyaPolicy = QafiyaPolicy.ALLOW_SAUTI,
    ) -> tuple[LineQafiya, ...]:
        """How each rhyming line rhymes: by its letters, by sound only, or not."""
        return self.services.qafiya_status(lines, form, policy)

    def islah(self, lines: Sequence[str], meter: str | None = None) -> Review:
        """A draft against its own meter, or the one with the slug ``meter``."""
        return review_text(self.services, "\n".join(lines), meter)

    def meters(self) -> Sequence[Meter]:
        return self.services.registry.meters()


def load(data_dir: Path | None = None) -> Ahang:
    """The engines with the data of the package, or of another folder."""
    return Ahang(build_services(data_dir or default_data_dir()))
