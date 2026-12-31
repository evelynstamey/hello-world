from collections.abc import Callable
from xml.etree.ElementTree import Element
from xml.etree.ElementTree import ParseError

from defusedxml import DefusedXmlException
from defusedxml.ElementTree import fromstring
from pydantic import ValidationError

from contract import Delivery
from contract import Verdict

MAX_DRAWING_BYTES = 100_000
SVG = "{http://www.w3.org/2000/svg}"
SAFE_ELEMENTS = {
    f"{SVG}{name}"
    for name in (
        "svg g defs title desc path rect circle ellipse line polyline polygon text tspan "
        "linearGradient radialGradient stop clipPath mask pattern use "
        "animate animateTransform animateMotion"
    ).split()
}
# Characters that one glyph alone does not tell apart. Case is ignored as well.
LOOKALIKES = ({"l", "I", "|"}, {"o", "O", "0"})


def inspect(character: str, delivery: object, read: Callable[[str], str]) -> Verdict:
    """Judge anything a Supplier sent. A malformed delivery is a rejection.

    `read` says what a safe drawing shows, and raises ValueError for one that cannot be
    drawn. Anything else it raises is passed on, because then QA has no verdict to give.
    """
    reason = _fault(character, delivery, read)
    return Verdict(approved=reason is None, reason=reason)


def reads_as(character: str, reading: str) -> bool:
    accepted = {character, character.lower(), character.upper()}
    for group in LOOKALIKES:
        if character in group:
            accepted |= group
    return reading in accepted


def _fault(character: str, raw: object, read: Callable[[str], str]) -> str | None:
    try:
        delivery = Delivery.model_validate(raw)
    except ValidationError as error:
        first = error.errors()[0]
        field = ".".join(map(str, first["loc"])) or "delivery"
        return f"Breaks the Contract: {field}: {first['msg']}"
    if delivery.character != character:
        return f"Shows {delivery.character!r}, but {character!r} was ordered"
    return _drawing_fault(delivery.drawing) or _reading_fault(
        character, delivery.drawing, read
    )


def _reading_fault(
    character: str, drawing: str, read: Callable[[str], str]
) -> str | None:
    try:
        reading = read(drawing)
    except ValueError as error:
        return f"Drawing cannot be shown: {error}"
    if reads_as(character, reading):
        return None
    return f"Reads as {reading[:20]!r}, not {character!r}"


def _drawing_fault(drawing: str) -> str | None:
    if len(drawing.encode(errors="replace")) > MAX_DRAWING_BYTES:
        return f"Drawing is larger than {MAX_DRAWING_BYTES} bytes"
    if "<?" in drawing:
        return "Drawing contains a processing instruction"
    try:
        root = fromstring(drawing, forbid_dtd=True)
    except (ParseError, DefusedXmlException, ValueError) as error:
        return f"Drawing is not safe, readable XML: {error or type(error).__name__}"
    if root.tag != f"{SVG}svg":
        return "Drawing is not an SVG document"
    return next(
        (fault for element in root.iter() if (fault := _element_fault(element))), None
    )


def _element_fault(element: Element) -> str | None:
    if element.tag not in SAFE_ELEMENTS:
        return f"Drawing uses a forbidden element: {element.tag}"
    for name, value in element.attrib.items():
        # An animation can write any attribute, so its target is held to the same rules.
        target = value if name == "attributeName" else name
        local = target.rpartition("}")[2].rpartition(":")[2].strip().lower()
        text = value.lower().replace(" ", "")
        if (
            local.startswith("on")
            or (
                local == "href"
                and (name == "attributeName" or not text.startswith("#"))
            )
            or "\\" in text
            or "url(" in text.replace("url(#", "")
        ):
            return f"Drawing uses a forbidden attribute: {name}"
    return None
