"""The plain default Supplier. One codebase, run once per Supplier Seat with a different CHARACTER."""

import os
from html import escape

from contract.serve import Made
from contract.serve import supplier_app


def draw(character: str) -> str:
    hue = ord(character) * 47 % 360
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 120">'
        f'<text x="50" y="95" text-anchor="middle" font-family="sans-serif" font-size="100" '
        f'font-weight="bold" fill="hsl({hue}, 80%, 50%)">{escape(character)}</text></svg>'
    )


def create_app():
    character = os.environ["CHARACTER"]
    return supplier_app(
        character, lambda *_: Made(draw(character), "Typed it on a keyboard.")
    )
