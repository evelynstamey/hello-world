"""The Supplier that draws letters from a hat until AI says that one is the letter wanted.

The hat holds only what looks like a W, so AI is asked about twice for each Letter. Each draw is
one Supplier Round. A drawn letter goes back in the hat, so a draw can repeat.
"""

import os
import random
from collections.abc import Callable
from collections.abc import Sequence
from pathlib import Path

from hat import judge

from contract.serve import Made
from contract.serve import supplier_app

# Two are the letter W, and two only look like it: a pair of Vs and a Greek omega.
HAT = ("W", "w", "VV", "ω")
# Each draw is an AI call, so this is what stops the spending if AI keeps saying no.
DRAW_LIMIT = 100


def draw_letters(
    accepts: Callable[[str], bool], pick: Callable[[Sequence[str]], str] = random.choice
) -> list[str]:
    """Draw until `accepts` says yes. The last of the letters returned is the one it took."""
    drawn: list[str] = []
    while len(drawn) < DRAW_LIMIT:
        drawn.append(pick(HAT))
        if accepts(drawn[-1]):
            return drawn
    raise RuntimeError(f"Drew {DRAW_LIMIT} letters, and AI said yes to none")


def picture(letter: str) -> str:
    """The letter that was drawn, even if AI was wrong to accept it."""
    # "VV" is two glyphs, which are squeezed to fit.
    squeeze = (
        ' textLength="90" lengthAdjust="spacingAndGlyphs"' if len(letter) > 1 else ""
    )
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 120">'
        '<linearGradient id="silk" x1="0" y1="0" x2="1" y2="1">'
        '<stop offset="0" stop-color="#7b2ff7"/><stop offset="1" stop-color="#f107a3"/>'
        "</linearGradient>"
        '<text x="50" y="95" text-anchor="middle" font-family="serif" font-size="90" '
        f'font-weight="bold" fill="url(#silk)"{squeeze}>{letter}</text></svg>'
    )


def create_app():
    character = os.environ["CHARACTER"]
    gateway_key = Path(os.environ["GATEWAY_KEY_FILE"]).read_text().strip()
    ai = judge.client(os.environ["GATEWAY_URL"], gateway_key)

    def make(attempt_id: str, feedback: str | None) -> Made:
        # Feedback is no use here: chance picks the letter.
        drawn = draw_letters(
            lambda letter: judge.is_the_letter(ai, character, letter, attempt_id)
        )
        evidence = (
            f"Drew {', '.join(drawn)} from a hat. AI said that the last one "
            f"is the letter {character}."
        )
        return Made(picture(drawn[-1]), evidence, len(drawn))

    return supplier_app(character, make)
