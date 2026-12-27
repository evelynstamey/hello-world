"""Everything goes through the Publisher's interface.

Postgres is real. The Suppliers, QA and the AI Gateway are fakes.
"""

import json
import time
from collections import deque
from dataclasses import dataclass
from dataclasses import field
from datetime import timedelta
from decimal import Decimal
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
from publisher.orders import Cost
from publisher.orders import SupplierFailed
from publisher.site import Folder
from publisher.site import Site

WORKING = None


@dataclass
class FakeSupplier:
    """Answers each collect with the next of `answers`, then with good Letters forever."""

    character: str
    answers: deque[Any] = field(default_factory=deque)
    feedback: list[str | None] = field(default_factory=list)
    started: list[str] = field(default_factory=list)  # every ID, duplicates included
    held: set[int] = field(default_factory=set)  # which of `started` are still working
    crashes: int = 0  # how many starts end the Publisher before it hears the answer
    name: str = "fake"
    time_limit: float = 60

    def start(self, attempt_id: str, feedback: str | None) -> None:
        self.started.append(attempt_id)
        self.feedback.append(feedback)
        if self.crashes:
            self.crashes -= 1
            raise RuntimeError("The Publisher stopped")

    def collect(self, attempt_id: str) -> object | None:
        if self.started.index(attempt_id) in self.held:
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


@dataclass
class FakeGateway:
    """Every Order Attempt costs `spent`."""

    spent: str = "0.0006"
    down: bool = False
    asked: list[str] = field(default_factory=list)  # every ID, failures included

    def __call__(self, attempt_id: str) -> Cost:
        self.asked.append(attempt_id)
        if self.down:
            raise ConnectionError("The AI Gateway is out")
        return Cost(1, 30, 0, 0, 20, Decimal(self.spent))


class Corporation:
    def __init__(self, database_url, directory, qa=fake_qa, home=None):
        # Two Positions, "H" and "i". A fresh name for each test keeps the Orders apart.
        self.greeting = "H i" + " " * (uuid4().int % 10**6)
        self.database_url, self.directory, self.qa = database_url, directory, qa
        self.home = home or Folder(directory)
        self.suppliers = {character: FakeSupplier(character) for character in "Hi"}
        self.age_limit = timedelta(days=1)
        self.gateway = FakeGateway()
        self.settling_time = timedelta(hours=1)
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
        self.ledger = Ledger(connection, self.greeting, self.settling_time)
        self.publisher = Publisher(
            self.greeting,
            self.ledger,
            Fulfilment(self.suppliers, lambda *a: self.qa(*a), 3, checkpointer),
            Site(self.home, self.greeting),
            lambda attempt_id: self.gateway(attempt_id),
            self.age_limit,
        )

    def pass_the_age_limit(self):
        self.age_limit = timedelta(seconds=-1)
        self.restart()

    def order_attempts(self):
        """What the Ledger keeps about each settled Order, oldest first."""
        rows = self.connections[-1].execute(
            "SELECT attempts FROM orders "
            "WHERE greeting = %s AND settled_at IS NOT NULL ORDER BY id",
            (self.greeting,),
        )
        return [row["attempts"] for row in rows]

    def costs(self):
        """What the Ledger keeps about the cost of each Order Attempt, by its ID."""
        rows = self.connections[-1].execute(
            "SELECT order_attempt_id, cost_usd FROM order_attempt_costs "
            "JOIN orders ON orders.id = order_id WHERE greeting = %s",
            (self.greeting,),
        )
        return {row["order_attempt_id"]: row["cost_usd"] for row in rows}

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


def test_a_newer_letter_closes_the_older_open_order_for_its_position(corporation):
    h, i = corporation.suppliers["H"], corporation.suppliers["i"]
    h.held.add(0)
    i.held.add(0)
    corporation.publisher.submit()
    corporation.publisher.work()
    corporation.publisher.submit([0])
    corporation.publisher.work()
    assert corporation.publisher.work() == 1  # only the Order for "i" still waits

    older, newer = corporation.order_attempts()
    assert [attempt["id"] for attempt in older] == h.started[:1]
    assert older[0]["reason"] == "A newer Order filled its Position"
    assert newer[0]["outcome"] == "approved"

    h.held.clear()
    i.held.clear()
    corporation.work_until_settled()
    assert corporation.page()[0]["provenance"]["order"] == (
        corporation.ledger.current_letters()[0].order_id
    )
    assert h.feedback == [None, None]


def test_a_newer_order_that_fails_leaves_the_older_one_open(corporation):
    supplier = corporation.suppliers["H"]
    supplier.held.add(0)
    corporation.publisher.submit([0])
    corporation.publisher.work()
    supplier.answers.extend([SupplierFailed("on strike")] * 3)
    corporation.publisher.submit([0])
    still_open = [corporation.publisher.work() for _ in range(5)]
    assert still_open[-1] == 1  # the newer Order has failed
    supplier.held.clear()
    corporation.work_until_settled()
    assert len(corporation.ledger.current_letters()) == 1


def test_an_order_survives_a_restart_without_starting_again(corporation):
    corporation.suppliers["H"].answers.extend([WORKING, WORKING])
    corporation.publisher.submit()
    corporation.publisher.work()
    corporation.publisher.work()
    corporation.restart()
    corporation.work_until_settled()
    assert corporation.suppliers["H"].feedback == [None]
    assert corporation.page()


def test_a_crash_during_start_repeats_the_same_order_attempt(corporation):
    supplier = corporation.suppliers["H"]
    supplier.crashes = 1
    corporation.publisher.submit()
    corporation.publisher.work()
    corporation.restart()
    corporation.work_until_settled()
    first, again = supplier.started
    assert first == again
    assert corporation.page()[0]["provenance"]["orderAttempts"] == 1


def test_every_order_attempt_has_its_own_id_and_the_ledger_keeps_it(corporation):
    supplier = corporation.suppliers["H"]
    supplier.answers.append(supplier.letter("bad"))
    corporation.publisher.submit()
    corporation.work_until_settled()
    letter = corporation.ledger.current_letters()[0]
    assert [attempt["id"] for attempt in letter.attempts] == supplier.started
    assert len(set(supplier.started)) == 2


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


def test_an_outage_at_qa_cannot_hold_an_order_past_its_age_limit(corporation):
    corporation.publisher.submit()
    corporation.work_until_settled()
    before = corporation.page()

    def broken(*_):
        raise ConnectionError("The AI Budget is spent")

    corporation.qa = broken
    corporation.publisher.submit()
    for _ in range(3):
        assert corporation.publisher.work() == 2
    corporation.pass_the_age_limit()
    assert corporation.publisher.work() == 0
    assert corporation.page() == before

    # The unfinished Order Attempt keeps its ID, so its cost can still be counted.
    [attempt] = corporation.order_attempts()[2]
    assert attempt["id"] == corporation.suppliers["H"].started[1]
    assert (attempt["outcome"], attempt["reason"]) == ("failed", "Passed its age limit")


def test_an_order_past_its_age_limit_never_starts(corporation):
    corporation.publisher.submit()
    corporation.pass_the_age_limit()
    assert corporation.publisher.work() == 0
    assert corporation.suppliers["H"].started == []
    assert corporation.order_attempts() == [[], []]


def test_after_an_outage_only_the_newest_order_asks_qa(corporation):
    asked = []

    def broken(*_):
        raise ConnectionError("The AI Budget is spent")

    def counted(*arguments):
        asked.append(arguments)
        return fake_qa(*arguments)

    corporation.qa = broken
    for _ in range(3):
        corporation.publisher.submit([0])
        corporation.publisher.work()
        corporation.publisher.work()
    corporation.qa = counted
    assert corporation.publisher.work() == 0
    assert len(asked) == 1


def test_a_second_process_stops_while_another_is_working(corporation):
    first = corporation.publisher
    corporation.restart()
    second = corporation.publisher
    second_is_working = False
    open_after_second = []

    def qa(*arguments):
        # The first process is working now. The second must return and leave the Orders alone.
        nonlocal second_is_working
        if second_is_working:
            pytest.fail("Both processes are working")
        second_is_working = True
        second.work_until_done(pause=0)
        second_is_working = False
        open_after_second.append(len(corporation.ledger.open_orders()))
        return fake_qa(*arguments)

    corporation.qa = qa
    first.submit()
    first.work_until_done(pause=0)
    assert open_after_second == [2, 1]
    assert [len(s.started) for s in corporation.suppliers.values()] == [1, 1]
    assert corporation.page()


def test_an_order_submitted_as_work_ends_is_not_stranded(corporation, monkeypatch):
    first = corporation.publisher
    corporation.restart()
    second = corporation.publisher
    work = first.work
    late = [0]

    def work_then_submit():
        still_open = work()
        if not still_open and late:
            # The first process has seen no open Orders, but still holds the lock.
            second.submit([late.pop()])
            second.work_until_done(pause=0)
            assert len(corporation.ledger.open_orders()) == 1
        return still_open

    monkeypatch.setattr(first, "work", work_then_submit)
    first.submit()
    first.work_until_done(pause=0)
    assert not late
    assert corporation.ledger.open_orders() == []
    assert len(corporation.suppliers["H"].started) == 2


def test_an_unknown_position_is_refused(corporation):
    with pytest.raises(ValueError, match="No such Position"):
        corporation.publisher.submit([99])


class UnreliableHome(Folder):
    """A Folder that can be down, and counts how often it is used."""

    def __init__(self, directory):
        super().__init__(directory)
        self.down, self.tries = False, 0

    def update(self, files):
        self.tries += 1
        if self.down:
            raise ConnectionError("No route to the site")
        super().update(files)


@pytest.fixture
def unreliable(database_url, tmp_path):
    home = UnreliableHome(tmp_path / "site")
    corporation = Corporation(database_url, tmp_path / "site", home=home)
    yield corporation
    for connection in corporation.connections:
        connection.close()


def test_an_outage_at_the_site_does_not_stop_work_on_orders(unreliable):
    unreliable.home.down = True
    unreliable.publisher.submit()
    with pytest.raises(RuntimeError, match="out of date"):
        unreliable.publisher.work_until_done(pause=0)
    assert not unreliable.ledger.open_orders()

    unreliable.home.down = False
    unreliable.publisher.work_until_done(pause=0)
    assert [letter["character"] for letter in unreliable.page()] == ["H", "i"]


def test_waiting_for_an_order_writes_nothing_again(unreliable):
    unreliable.publisher.submit()
    unreliable.work_until_settled()
    before = unreliable.home.tries
    unreliable.suppliers["H"].held.add(1)
    unreliable.publisher.submit([0])
    for _ in range(5):
        assert unreliable.publisher.work() == 1
    assert unreliable.home.tries == before


def test_an_outage_at_the_site_is_not_hammered(unreliable):
    unreliable.publisher.submit()
    unreliable.work_until_settled()
    unreliable.home.down = True
    unreliable.publisher.submit([0])
    unreliable.work_until_settled()
    before = unreliable.home.tries
    for _ in range(5):
        unreliable.publisher.work()
    assert unreliable.home.tries == before


def test_the_cost_of_each_order_attempt_is_saved_with_it(corporation):
    supplier = corporation.suppliers["H"]
    supplier.answers.append(supplier.letter("bad"))
    corporation.publisher.submit()
    corporation.work_until_settled()
    started = supplier.started + corporation.suppliers["i"].started
    assert corporation.costs() == dict.fromkeys(started, Decimal("0.0006"))
    corporation.publisher.work()
    assert sorted(corporation.gateway.asked) == sorted(started)  # each asked once


def test_an_ended_order_attempt_is_priced_while_its_order_is_open(corporation):
    supplier = corporation.suppliers["H"]
    supplier.answers.append(supplier.letter("bad"))
    supplier.held.add(1)  # the second Order Attempt never ends
    corporation.publisher.submit([0])
    for _ in range(3):
        assert corporation.publisher.work() == 1
    assert corporation.gateway.asked == supplier.started[:1]


def test_an_outage_at_the_ai_gateway_loses_and_blocks_nothing(corporation):
    corporation.gateway.down = True
    corporation.publisher.submit()
    corporation.publisher.work_until_done(pause=0)
    assert corporation.page()
    assert len(corporation.gateway.asked) == 1  # it is not hammered
    assert list(corporation.costs().values()) == [None, None]

    corporation.gateway.down = False
    corporation.restart()
    corporation.publisher.work()
    assert list(corporation.costs().values()) == [Decimal("0.0006")] * 2


def test_the_cost_of_a_failed_order_attempt_is_asked_again_later(corporation):
    """Its Supplier may still have had an AI call in flight."""
    corporation.settling_time = timedelta(seconds=1)
    corporation.restart()
    supplier = corporation.suppliers["H"]
    supplier.answers.append(SupplierFailed("on strike"))
    corporation.publisher.submit([0])
    corporation.gateway.spent = "0"
    corporation.work_until_settled()
    failed, approved = supplier.started
    assert corporation.costs() == {failed: 0, approved: 0}

    time.sleep(1.1)
    corporation.gateway.spent = "0.0002"
    corporation.publisher.work()
    corporation.publisher.work()
    assert corporation.costs() == {failed: Decimal("0.0002"), approved: 0}
    assert corporation.gateway.asked.count(failed) == 2
