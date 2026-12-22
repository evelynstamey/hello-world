"""Publishes the Greeting as data files for the page. Hides their layout and safe replacement."""

import json
import os
from collections.abc import Sequence
from pathlib import Path

from publisher.orders import Letter
from publisher.orders import positions


class Site:
    def __init__(self, directory: Path, greeting: str):
        self._directory = directory
        self._greeting = greeting

    def publish(self, letters: Sequence[Letter]) -> None:
        """Safe to repeat. Does nothing until every Position has a Current Letter."""
        if len(letters) < len(positions(self._greeting)):
            return
        self._directory.mkdir(parents=True, exist_ok=True)
        # Drawings go first, under names that never change, so the index never points at nothing.
        for letter in letters:
            self._write(f"{letter.order_id}.svg", letter.delivery.drawing)
        index = {
            "greeting": self._greeting,
            "letters": [_entry(letter) for letter in letters],
        }
        self._write("greeting.json", json.dumps(index, indent=2))

    def _write(self, name: str, text: str) -> None:
        path = self._directory / name
        if path.exists() and path.read_text() == text:
            return
        draft = path.with_suffix(".draft")
        draft.write_text(text)
        os.replace(draft, path)


def _entry(letter: Letter) -> dict[str, object]:
    outcomes = [attempt["outcome"] for attempt in letter.attempts]
    return {
        "position": letter.position,
        "character": letter.delivery.character,
        "drawing": f"{letter.order_id}.svg",
        # Facts only. Evidence and rejection reasons can be AI-written, so they stay private.
        "provenance": {
            "order": letter.order_id,
            "supplier": letter.attempts[-1]["supplier"],
            "orderAttempts": len(outcomes),
            "qaRejections": outcomes.count("rejected"),
            "supplierRounds": letter.delivery.supplier_rounds,
            "seconds": round(letter.delivery.seconds, 3),
        },
    }
