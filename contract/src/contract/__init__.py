"""What the Publisher, QA and the Suppliers agree on, and the only package they share."""

from typing import Annotated
from typing import Literal

from pydantic import BaseModel
from pydantic import ConfigDict
from pydantic import Field

Character = Annotated[str, Field(min_length=1, max_length=1, pattern=r"\S")]


class _Message(BaseModel):
    model_config = ConfigDict(frozen=True)


class Delivery(_Message):
    """What every Supplier must deliver, however it works."""

    character: Character
    drawing: str = Field(description="A colorful SVG document")
    evidence: str = Field(min_length=1, description="How the Letter was made")
    seconds: float = Field(ge=0)
    supplier_rounds: int = Field(ge=1)


class OrderAttemptRequest(_Message):
    id: str = Field(
        min_length=1,
        description="Made by the Publisher and different for every Order Attempt. "
        "Starting the same one again changes nothing. "
        "Send it to the AI Gateway with each AI call.",
    )
    feedback: str | None = Field(
        None, description="Why the previous Order Attempt failed"
    )


class OrderAttemptResult(_Message):
    state: Literal["working", "delivered", "failed"]
    delivery: Delivery | None = None
    reason: str | None = None


class InspectionRequest(_Message):
    character: Character
    delivery: object = Field(
        description="Unchecked, because only QA can reject a Letter"
    )


class Verdict(_Message):
    approved: bool
    reason: str | None = None
