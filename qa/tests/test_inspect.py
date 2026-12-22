import pytest

from qa import inspect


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
    assert inspect("H", delivery(body)).approved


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
    verdict = inspect("H", bad)
    assert not verdict.approved
    assert verdict.reason
