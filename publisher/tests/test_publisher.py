"""Everything goes through the Publisher's interface.

Postgres is real. The Suppliers and QA are fakes.
"""

import json
from collections import deque
from dataclasses import dataclass
from dataclasses import field
from typing import Any
from uuid import uuid4

import pytest
from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import Connection
from psycopg.rows import DictRow
from psycopg.rows import dict_row

from contract import Verdict
from publisher import Publisher
from publisher.fulfilment import Fulfilment
from publisher.ledger import Ledger
from publisher.orders import SupplierFailed
from publisher.site import Site

WORKING = None


@dataclass
class FakeSupplier:
    """Answers each collect with the next of `answers`, then with good Letters forever."""

    character: str
    answers: deque[Any] = field(default_factory=deque)
    feedback: list[str | None] = field(default_factory=list)
    held: set[str] = field(default_factory=set)  # Order Attempts that are still working
    name: str = "fake"
    time_limit: float = 60

    def start(self, feedback: str | None) -> str:
        self.feedback.append(feedback)
        return str(len(self.feedback))

    def collect(self, attempt_id: str) -> object | None:
        if attempt_id in self.held:
            return WORKING
        answer = self.answers.popleft() if self.answers else self.letter("good")
        if isinstance(answer, Exception):
            raise answer
        return answer

    def letter(self, drawing: str) -> dict[str, object]:
        return {
            "character": self.character,
            "drawing": drawing,
            "evidence": "secret",
            "seconds": 1,
            "supplier_rounds": 2,
        }


def fake_qa(character: str, delivery: object) -> Verdict:
    assert isinstance(delivery, dict)
    if delivery["drawing"] == "bad":
        return Verdict(approved=False, reason="ugly")
    return Verdict(approved=True)


class Corporation:
    def __init__(self, database_url, directory, qa=fake_qa):
        # Two Positions, "H" and "i". A fresh name for each test keeps the Orders apart.
        self.greeting = "H i" + " " * (uuid4().int % 10**6)
        self.database_url, self.directory, self.qa = database_url, directory, qa
        self.suppliers = {character: FakeSupplier(character) for character in "Hi"}
        self.connections = []
        self.restart()

    def restart(self):
        """A new Publisher process that remembers only what is in the database."""
        connection = Connection[DictRow].connect(
            self.database_url, autocommit=True, row_factory=dict_row
        )
        self.connections.append(connection)
        checkpointer = PostgresSaver(connection)
        checkpointer.setup()
        self.publisher = Publisher(
            self.greeting,
            Ledger(connection, self.greeting),
            Fulfilment(self.suppliers, lambda *a: self.qa(*a), 3, checkpointer),
            Site(self.directory, self.greeting),
        )

    def work_until_settled(self):
        for _ in range(20):
            if not self.publisher.work():
                return
        pytest.fail("Orders never settled")

    def page(self):
        path = self.directory / "greeting.json"
        return json.loads(path.read_text())["letters"] if path.exists() else None


@pytest.fixture
def corporation(database_url, tmp_path):
    corporation = Corporation(database_url, tmp_path / "site")
    yield corporation
    for connection in corporation.connections:
        connection.close()


def test_a_bulk_order_publishes_every_position(corporation):
    corporation.publisher.submit()
    corporation.work_until_settled()
    assert [letter["character"] for letter in corporation.page()] == ["H", "i"]
    assert "secret" not in json.dumps(corporation.page())


def test_a_new_greeting_waits_for_every_position(corporation):
    corporation.publisher.submit([0])
    corporation.work_until_settled()
    assert corporation.page() is None


def test_a_rejected_letter_is_tried_again_with_feedback(corporation):
    supplier = corporation.suppliers["H"]
    supplier.answers.append(supplier.letter("bad"))
    corporation.publisher.submit()
    corporation.work_until_settled()
    assert supplier.feedback == [None, "ugly"]
    provenance = corporation.page()[0]["provenance"]
    assert (provenance["orderAttempts"], provenance["qaRejections"]) == (2, 1)


def test_a_failed_order_keeps_the_current_letter(corporation):
    corporation.publisher.submit()
    corporation.work_until_settled()
    before = corporation.page()
    corporation.suppliers["H"].answers.extend([SupplierFailed("on strike")] * 3)
    corporation.publisher.submit([0])
    corporation.work_until_settled()
    assert corporation.page() == before


def test_a_silent_supplier_runs_out_of_time(corporation):
    supplier = corporation.suppliers["H"]
    supplier.time_limit = -1
    supplier.answers.append(WORKING)
    corporation.publisher.submit()
    corporation.work_until_settled()
    assert supplier.feedback == [None, "Passed its time limit"]


def test_a_late_letter_never_replaces_one_from_a_newer_order(corporation):
    supplier = corporation.suppliers["H"]
    supplier.held.add("1")
    corporation.publisher.submit()
    corporation.publisher.work()
    corporation.publisher.submit([0])
    corporation.publisher.work()
    assert corporation.publisher.work() == 1  # only the older Order still waits
    newer = corporation.page()

    supplier.held.clear()
    corporation.work_until_settled()
    assert supplier.feedback == [None, None]
    assert corporation.page() == newer


def test_an_order_survives_a_restart_without_starting_again(corporation):
    corporation.suppliers["H"].answers.extend([WORKING, WORKING])
    corporation.publisher.submit()
    corporation.publisher.work()
    corporation.publisher.work()
    corporation.restart()
    corporation.work_until_settled()
    assert corporation.suppliers["H"].feedback == [None]
    assert corporation.page()


def test_an_outage_at_qa_holds_orders_open_until_it_returns(corporation):
    def broken(*_):
        raise ConnectionError("QA is out")

    corporation.qa = broken
    corporation.publisher.submit()
    for _ in range(3):
        assert corporation.publisher.work() == 2
    corporation.qa = fake_qa
    corporation.work_until_settled()
    assert corporation.page()
    assert corporation.suppliers["H"].feedback == [None]


def test_an_unknown_position_is_refused(corporation):
    with pytest.raises(ValueError, match="No such Position"):
        corporation.publisher.submit([99])
