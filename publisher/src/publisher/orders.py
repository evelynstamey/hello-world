"""The Publisher's vocabulary and rules. Pure: no database, network or framework."""

from collections.abc import Callable
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from datetime import timedelta
from decimal import Decimal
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
    submitted_at: datetime


class OrderAttempt(TypedDict):
    id: str
    supplier: str
    outcome: Literal["approved", "rejected", "failed"]
    reason: str | None


@dataclass(frozen=True)
class Cost:
    """What the AI Gateway says one Order Attempt spent on AI."""

    ai_calls: int
    input_tokens: int
    cache_write_tokens: int
    cache_read_tokens: int
    output_tokens: int
    cost_usd: Decimal


def cost_may_still_grow(attempt: OrderAttempt) -> bool:
    """Whether to ask what it cost again later.

    The Supplier of a failed Order Attempt may still be waiting for an AI call, which the
    AI Gateway records only when it is answered.
    """
    return attempt["outcome"] == "failed"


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


def reason_to_close(
    order: Order, current_letters: Iterable[Letter], age_limit: timedelta, now: datetime
) -> str | None:
    """Why this open Order should end now without a Letter, or None if it should go on."""
    if any(
        letter.position == order.position and letter.order_id > order.id
        for letter in current_letters
    ):
        return "A newer Order filled its Position"
    if now - order.submitted_at > age_limit:
        return "Passed its age limit"
    return None


class SupplierFailed(Exception):
    """This Order Attempt will never produce a Letter."""


class Supplier(Protocol):
    @property
    def name(self) -> str: ...
    @property
    def time_limit(self) -> float: ...
    def start(self, attempt_id: str, feedback: str | None) -> None:
        """Begin this Order Attempt unless it has already begun, or raise SupplierFailed."""
        ...

    def collect(self, attempt_id: str) -> object | None:
        """Return the unchecked delivery, None while working, or raise SupplierFailed."""
        ...


Inspect = Callable[[str, object], Verdict]

CostOf = Callable[[str], Cost]
"""Asks what the Order Attempt with this ID cost."""
