"""aruuz-nigar v2 — classical Perso-Urdu prosody and rhyme.

Hexagonal layout:

* ``aruuz.core`` — pure, stateless contract: frozen models, protocols,
  ``ScoringConfig``.  No I/O, no framework imports.
* (later phases) ``aruuz.scansion``, ``aruuz.rhyme`` — engines;
  ``aruuz.adapters`` — thin FastAPI / FastMCP / Typer shells.
"""

__version__ = "0.2.0"
