from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest
from hat import DRAW_LIMIT
from hat import draw_letters
from hat import judge
from hat import picture


def test_draws_until_the_judge_says_yes():
    letters = iter("QAWZ")
    assert draw_letters(lambda letter: letter == "W", lambda _: next(letters)) == [
        "Q",
        "A",
        "W",
    ]


def test_gives_up_at_the_draw_limit():
    asked = []

    def never(letter):
        asked.append(letter)
        return False

    with pytest.raises(RuntimeError, match=str(DRAW_LIMIT)):
        draw_letters(never)
    assert len(asked) == DRAW_LIMIT == 100


def test_the_drawing_shows_the_drawn_letter():
    assert ">w</text>" in picture("w")
    assert "textLength" not in picture("w")
    assert "textLength" in picture("VV")


def ai(*texts):
    """An SDK whose one answer holds these texts."""
    client = MagicMock()
    client.messages.create.return_value = SimpleNamespace(
        content=[SimpleNamespace(type="text", text=text) for text in texts]
    )
    return client


@pytest.mark.parametrize("text, expected", [("Yes.", True), ("no\n", False)])
def test_reads_yes_and_no(text, expected):
    client = ai(text)
    assert judge.is_the_letter(client, "W", "Q", "attempt-1") is expected
    sent = client.messages.create.call_args.kwargs
    assert sent["extra_headers"] == {"Order-Attempt-Id": "attempt-1"}
    assert sent["messages"][0]["content"] == "Is this the letter W?\n\nQ"


@pytest.mark.parametrize("texts", [("Perhaps",), ()], ids=["other", "empty"])
def test_refuses_any_other_answer(texts):
    with pytest.raises(ValueError, match="neither yes nor no"):
        judge.is_the_letter(ai(*texts), "W", "Q", "attempt-1")
