"""Carries one Order to its end, across crashes and overnight waits. Hides LangGraph."""

import time
from collections.abc import Mapping
from typing import Literal
from typing import TypedDict
from uuid import uuid4

from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END
from langgraph.graph import START
from langgraph.graph import StateGraph
from langgraph.types import Command

from contract import Delivery
from publisher.orders import Inspect
from publisher.orders import Order
from publisher.orders import OrderAttempt
from publisher.orders import Settled
from publisher.orders import Supplier
from publisher.orders import SupplierFailed


class _State(TypedDict):
    character: str
    attempts: list[OrderAttempt]
    attempt_id: str
    started_at: float
    delivery: object


class Fulfilment:
    """Call `advance` until it returns a Settled, record that, then `forget` the Order.

    To end an Order early, call `close` instead of `advance`.
    """

    def __init__(
        self,
        suppliers: Mapping[str, Supplier],
        inspect: Inspect,
        attempt_limit: int,
        checkpointer: BaseCheckpointSaver,
    ):
        self._suppliers = suppliers
        self._inspect = inspect
        self._attempt_limit = attempt_limit
        self._checkpointer = checkpointer
        # Pausing before each collect is what lets one Order wait without holding up the others.
        self._graph = (
            StateGraph(_State)
            .add_node("assign_id", self._assign_id)
            .add_node("start", self._start)
            .add_node("collect", self._collect)
            .add_node("inspect", self._ask_qa)
            .add_edge(START, "assign_id")
            .add_edge("assign_id", "start")
            .compile(checkpointer, interrupt_before=["collect"])
        )

    def advance(self, order: Order) -> Settled | None:
        """Take the Order as far as it can go now. None means its Supplier is still working."""
        thread: RunnableConfig = {"configurable": {"thread_id": str(order.id)}}
        saved = self._graph.get_state(thread)
        if not saved.values or saved.next:
            begin: _State = {
                "character": order.character,
                "attempts": [],
                "attempt_id": "",
                "started_at": 0,
                "delivery": None,
            }
            self._graph.invoke(
                None if saved.values else begin, thread, durability="sync"
            )
            saved = self._graph.get_state(thread)
        if saved.next:
            return None
        attempts: list[OrderAttempt] = saved.values["attempts"]
        approved = attempts[-1]["outcome"] == "approved"
        delivery = (
            Delivery.model_validate(saved.values["delivery"]) if approved else None
        )
        return Settled(attempts, delivery)

    def close(self, order: Order, reason: str) -> Settled:
        """End the Order without a Letter, wherever it has got to.

        An unfinished Order Attempt is kept as a failed one, because its ID leads to its cost.
        The Supplier is not told, so it may still finish work that nobody will collect.
        """
        thread: RunnableConfig = {"configurable": {"thread_id": str(order.id)}}
        state = self._graph.get_state(thread).values
        attempts: list[OrderAttempt] = state.get("attempts", [])
        attempt_id: str = state.get("attempt_id", "")
        if attempt_id and attempt_id not in [attempt["id"] for attempt in attempts]:
            attempts = [
                *attempts,
                self._attempt(order.character, attempt_id, "failed", reason),
            ]
        return Settled(attempts, None)

    def ended(self, order: Order) -> list[OrderAttempt]:
        """The Order Attempts of an open Order that have ended."""
        thread: RunnableConfig = {"configurable": {"thread_id": str(order.id)}}
        return self._graph.get_state(thread).values.get("attempts", [])

    def forget(self, order: Order) -> None:
        self._checkpointer.delete_thread(str(order.id))

    def _assign_id(self, state: _State) -> dict[str, str]:
        """A step of its own, so that the ID is saved before the Supplier hears it.

        A crash during `start` then repeats the same Order Attempt instead of buying another.
        """
        return {"attempt_id": uuid4().hex}

    def _start(
        self, state: _State
    ) -> Command[Literal["assign_id", "collect", "__end__"]]:
        feedback = state["attempts"][-1]["reason"] if state["attempts"] else None
        try:
            self._suppliers[state["character"]].start(state["attempt_id"], feedback)
        except SupplierFailed as failure:
            return self._end_attempt(state, "failed", str(failure))
        return Command(update={"started_at": time.time()}, goto="collect")

    def _collect(
        self, state: _State
    ) -> Command[Literal["assign_id", "collect", "inspect", "__end__"]]:
        supplier = self._suppliers[state["character"]]
        try:
            delivery = supplier.collect(state["attempt_id"])
        except SupplierFailed as failure:
            return self._end_attempt(state, "failed", str(failure))
        if delivery is not None:
            return Command(update={"delivery": delivery}, goto="inspect")
        if time.time() - state["started_at"] > supplier.time_limit:
            return self._end_attempt(state, "failed", "Passed its time limit")
        return Command(goto="collect")

    def _ask_qa(self, state: _State) -> Command[Literal["assign_id", "__end__"]]:
        verdict = self._inspect(state["character"], state["delivery"])
        return self._end_attempt(
            state, "approved" if verdict.approved else "rejected", verdict.reason
        )

    def _end_attempt(
        self,
        state: _State,
        outcome: Literal["approved", "rejected", "failed"],
        reason: str | None,
    ) -> Command:
        attempt = self._attempt(
            state["character"], state["attempt_id"], outcome, reason
        )
        attempts = [*state["attempts"], attempt]
        finished = outcome == "approved" or len(attempts) >= self._attempt_limit
        return Command(
            update={"attempts": attempts}, goto=END if finished else "assign_id"
        )

    def _attempt(
        self,
        character: str,
        attempt_id: str,
        outcome: Literal["approved", "rejected", "failed"],
        reason: str | None,
    ) -> OrderAttempt:
        return {
            "id": attempt_id,
            "supplier": self._suppliers[character].name,
            "outcome": outcome,
            "reason": reason,
        }
