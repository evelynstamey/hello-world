"""The judge, with a fake Anthropic."""

from types import SimpleNamespace
from typing import Any

import pytest

from qa import judge


def ai(text, stop_reason="end_turn") -> Any:
    answer = SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text)], stop_reason=stop_reason
    )
    return SimpleNamespace(messages=SimpleNamespace(create=lambda **_: answer))


def test_reads_what_ai_says():
    assert judge.read(ai(" W\n"), b"png") == "W"


@pytest.mark.parametrize("text, stop_reason", [("", "end_turn"), ("I", "refusal")])
def test_no_reading_is_an_error(text, stop_reason):
    with pytest.raises(RuntimeError):
        judge.read(ai(text, stop_reason), b"png")
