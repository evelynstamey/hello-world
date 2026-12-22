"""The Publisher's vocabulary and rules. Pure: no database, network or framework."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal
from typing import Protocol
from typing import TypedDict

from contract import Delivery
from contract import Verdict


@dataclass(frozen=True)
class Position:
    index: int
    character: str


def positions(greeting: str) -> tuple[Position, ...]:
    characters = (character for character in greeting if not character.isspace())
    return tuple(
        Position(index, character) for index, character in enumerate(characters)
    )


@dataclass(frozen=True)
class Order:
    id: int
    position: int
    character: str


class OrderAttempt(TypedDict):
    supplier: str
    outcome: Literal["approved", "rejected", "failed"]
    reason: str | None


@dataclass(frozen=True)
class Settled:
    """How an Order ended. It failed if there is no delivery."""

    attempts: list[OrderAttempt]
    delivery: Delivery | None


@dataclass(frozen=True)
class Letter:
    order_id: int
    position: int
    delivery: Delivery
    attempts: list[OrderAttempt]


class SupplierFailed(Exception):
    """This Order Attempt will never produce a Letter."""


class Supplier(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def time_limit(self) -> float: ...
    def start(self, feedback: str | None) -> str:
        """Begin an Order Attempt and return its id, or raise SupplierFailed."""
        ...

    def collect(self, attempt_id: str) -> object | None:
        """Return the unchecked delivery, None while working, or raise SupplierFailed."""
        ...


Inspect = Callable[[str, object], Verdict]
