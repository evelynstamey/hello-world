"""Turns a drawing into the picture that AI looks at. Hides resvg."""

from pathlib import Path

import resvg_py

# Twice the size of the Suppliers' drawings, and a bound on a drawing of any shape.
WIDTH, HEIGHT = 200, 240
# The image for QA installs these fonts (Dockerfile). A laptop uses its own.
_DEJAVU = Path("/usr/share/fonts/truetype/dejavu")
_SERIF, _SANS = ("DejaVu Serif", "DejaVu Sans") if _DEJAVU.is_dir() else (None, None)


def render(drawing: str) -> bytes:
    """A PNG of a drawing on white, as it stands before any animation. Raises ValueError."""
    png = resvg_py.svg_to_bytes(
        svg_string=drawing,
        width=WIDTH,
        height=HEIGHT,
        background="#ffffff",
        font_family=_SERIF,
        serif_family=_SERIF,
        sans_serif_family=_SANS,
    )
    return bytes(png)
