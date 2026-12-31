import pytest

from qa import inspect
from qa.rendering import render


def reads(text):
    return lambda drawing: text


def delivery(body: str = '<circle r="5" fill="red"/>', **changes):
    drawing = f'<svg xmlns="http://www.w3.org/2000/svg">{body}</svg>'
    good = {
        "character": "H",
        "drawing": drawing,
        "evidence": "A pencil",
        "seconds": 1,
        "supplier_rounds": 1,
    }
    return good | changes


@pytest.mark.parametrize(
    "body",
    [
        '<circle r="5" fill="red"/>',
        '<animate attributeName="opacity" values="0;1" dur="1s"/>',
        '<defs><linearGradient id="g"/></defs><rect fill="url(#g)"/>',
    ],
)
def test_approves_a_harmless_drawing(body):
    assert inspect("H", delivery(body), reads("H")).approved


@pytest.mark.parametrize(
    "bad",
    [
        None,
        {},
        delivery(character="W"),
        delivery(evidence=""),
        delivery(drawing="not xml"),
        delivery(drawing="<html/>"),
        delivery(
            drawing='<!DOCTYPE x [<!ENTITY a "b">]><svg xmlns="http://www.w3.org/2000/svg"/>'
        ),
        delivery("<!--" + "x" * 100_000 + "-->"),
        delivery("<script>alert(1)</script>"),
        delivery("<foreignObject/>"),
        delivery('<rect onclick="alert(1)"/>'),
        delivery('<use href="https://example.com/x.svg#a"/>'),
        delivery('<animate attributeName="href" to="javascript:alert(1)"/>'),
        delivery('<rect style="fill: url(https://example.com)"/>'),
    ],
)
def test_rejects_with_a_reason(bad):
    verdict = inspect("H", bad, reads("H"))
    assert not verdict.approved
    assert verdict.reason


@pytest.mark.parametrize(
    "character, reading",
    [("W", "w"), ("w", "W"), ("l", "I"), ("l", "|"), ("o", "0"), ("o", "O")],
)
def test_approves_a_reading_that_one_glyph_cannot_tell_apart(character, reading):
    assert inspect(character, delivery(character=character), reads(reading)).approved


@pytest.mark.parametrize(
    "character, reading", [("W", "VV"), ("W", "ω"), ("l", "i"), ("H", "nothing")]
)
def test_rejects_a_drawing_that_reads_as_something_else(character, reading):
    verdict = inspect(character, delivery(character=character), reads(reading))
    assert not verdict.approved
    assert reading in verdict.reason


def test_rejects_a_drawing_that_cannot_be_drawn():
    def read(drawing):
        raise ValueError("no size")

    assert not inspect("H", delivery(), read).approved


def test_gives_no_verdict_when_ai_cannot_answer():
    def read(drawing):
        raise ConnectionError("AI is out")

    with pytest.raises(ConnectionError):
        inspect("H", delivery(), read)


def test_renders_a_png():
    assert render(delivery()["drawing"]).startswith(b"\x89PNG")
