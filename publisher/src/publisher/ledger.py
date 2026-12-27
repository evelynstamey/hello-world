"""Remembers Orders, Letters and what each Order Attempt cost. Hides Postgres."""

from collections.abc import Generator
from collections.abc import Iterable
from contextlib import contextmanager
from dataclasses import asdict
from datetime import timedelta

from psycopg import Connection
from psycopg.rows import DictRow
from psycopg.rows import class_row
from psycopg.types.json import Jsonb

from contract import Delivery
from publisher.orders import Cost
from publisher.orders import Letter
from publisher.orders import Order
from publisher.orders import OrderAttempt
from publisher.orders import Position
from publisher.orders import Settled
from publisher.orders import cost_may_still_grow

# Any fixed number, as long as nothing else in this database locks it.
_WORK_LOCK = 70007

_SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id           bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    greeting     text NOT NULL,
    position     int NOT NULL,
    character    text NOT NULL,
    submitted_at timestamptz NOT NULL DEFAULT now(),
    settled_at   timestamptz,
    attempts     jsonb,
    delivery     jsonb
)
"""

# A row appears when an Order Attempt ends, and the cost stays NULL until the AI Gateway
# answers. An answer is final if it was asked at `final_from` or later.
_COSTS_SCHEMA = """
CREATE TABLE IF NOT EXISTS order_attempt_costs (
    order_attempt_id   text PRIMARY KEY,
    order_id           bigint NOT NULL REFERENCES orders,
    final_from         timestamptz NOT NULL,
    asked_at           timestamptz,
    ai_calls           int,
    input_tokens       bigint,
    cache_write_tokens bigint,
    cache_read_tokens  bigint,
    output_tokens      bigint,
    cost_usd           numeric
)
"""


class Ledger:
    """Needs an autocommit connection that returns rows as dicts."""

    def __init__(
        self,
        connection: Connection[DictRow],
        greeting: str,
        settling_time: timedelta = timedelta(hours=1),
    ):
        """`settling_time` is how long a cost that may still grow takes to become final."""
        self._connection = connection
        self._greeting = greeting
        self._settling_time = settling_time
        connection.execute(_SCHEMA)
        connection.execute(_COSTS_SCHEMA)

    @contextmanager
    def work_lock(self) -> Generator[bool]:
        """Yields whether this process may work. False means another one already is.

        The lock belongs to the connection, so Postgres releases it if the process crashes.
        """
        row = self._connection.execute(
            "SELECT pg_try_advisory_lock(%s) AS locked", (_WORK_LOCK,)
        ).fetchone()
        locked = bool(row and row["locked"])
        try:
            yield locked
        finally:
            if locked:
                self._connection.execute("SELECT pg_advisory_unlock(%s)", (_WORK_LOCK,))

    def submit(self, positions: Iterable[Position]) -> None:
        with self._connection.transaction():
            for position in positions:
                self._connection.execute(
                    "INSERT INTO orders (greeting, position, character) VALUES (%s, %s, %s)",
                    (self._greeting, position.index, position.character),
                )

    def open_orders(self) -> list[Order]:
        """Newest first, so that a new Letter can close older Orders before they cost more."""
        with self._connection.cursor(row_factory=class_row(Order)) as cursor:
            return cursor.execute(
                "SELECT id, position, character, submitted_at FROM orders "
                "WHERE greeting = %s AND settled_at IS NULL ORDER BY id DESC",
                (self._greeting,),
            ).fetchall()

    def settle(self, order: Order, settled: Settled) -> None:
        delivery = settled.delivery and Jsonb(settled.delivery.model_dump())
        with self._connection.transaction():
            self._connection.execute(
                "UPDATE orders SET settled_at = now(), attempts = %s, delivery = %s "
                "WHERE id = %s",
                (Jsonb(settled.attempts), delivery, order.id),
            )
            self.note_ended(order, settled.attempts)

    def note_ended(self, order: Order, attempts: Iterable[OrderAttempt]) -> None:
        """Remember to ask what these Order Attempts cost. Safe to repeat."""
        for attempt in attempts:
            wait = self._settling_time if cost_may_still_grow(attempt) else timedelta()
            self._connection.execute(
                "INSERT INTO order_attempt_costs (order_attempt_id, order_id, final_from) "
                "VALUES (%s, %s, now() + %s) ON CONFLICT DO NOTHING",
                (attempt["id"], order.id, wait),
            )

    def costs_due(self) -> list[str]:
        """The IDs of the Order Attempts whose cost should be asked now."""
        rows = self._connection.execute(
            "SELECT order_attempt_id FROM order_attempt_costs "
            "JOIN orders ON orders.id = order_id "
            "WHERE greeting = %s AND (asked_at IS NULL "
            "OR (asked_at < final_from AND final_from <= now())) "
            "ORDER BY order_id, order_attempt_id",
            (self._greeting,),
        ).fetchall()
        return [row["order_attempt_id"] for row in rows]

    def save_cost(self, order_attempt_id: str, cost: Cost) -> None:
        self._connection.execute(
            "UPDATE order_attempt_costs SET asked_at = now(), ai_calls = %(ai_calls)s, "
            "input_tokens = %(input_tokens)s, "
            "cache_write_tokens = %(cache_write_tokens)s, "
            "cache_read_tokens = %(cache_read_tokens)s, "
            "output_tokens = %(output_tokens)s, cost_usd = %(cost_usd)s "
            "WHERE order_attempt_id = %(id)s",
            {**asdict(cost), "id": order_attempt_id},
        )

    def current_letters(self) -> list[Letter]:
        """The Approved Letter from the newest Order in each Position, whenever QA approved it."""
        rows = self._connection.execute(
            "SELECT DISTINCT ON (position) id, position, delivery, attempts FROM orders "
            "WHERE greeting = %s AND delivery IS NOT NULL ORDER BY position, id DESC",
            (self._greeting,),
        ).fetchall()
        return [
            Letter(
                row["id"],
                row["position"],
                Delivery.model_validate(row["delivery"]),
                row["attempts"],
            )
            for row in rows
        ]
