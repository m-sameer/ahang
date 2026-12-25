"""ahang — classical Perso-Urdu prosody and rhyme.

Hexagonal layout:

* ``aruuz.core`` — pure, stateless contract: frozen models, protocols,
  ``ScoringConfig``.  No I/O, no framework imports.
* ``aruuz.scansion``, ``aruuz.rhyme``, ``aruuz.islah`` — engines.
* ``aruuz.adapters`` — thin FastAPI / FastMCP / Typer shells.

``import ahang`` is the short way in.
"""

__version__ = "0.2.0"
