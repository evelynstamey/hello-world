"""Remembers Orders and Letters. Hides Postgres."""

from collections.abc import Generator
from collections.abc import Iterable
from contextlib import contextmanager

from psycopg import Connection
from psycopg.rows import DictRow
from psycopg.rows import class_row
from psycopg.types.json import Jsonb

from contract import Delivery
from publisher.orders import Letter
from publisher.orders import Order
from publisher.orders import Position
from publisher.orders import Settled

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


class Ledger:
    """Needs an autocommit connection that returns rows as dicts."""

    def __init__(self, connection: Connection[DictRow], greeting: str):
        self._connection = connection
        self._greeting = greeting
        connection.execute(_SCHEMA)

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
        self._connection.execute(
            "UPDATE orders SET settled_at = now(), attempts = %s, delivery = %s WHERE id = %s",
            (Jsonb(settled.attempts), delivery, order.id),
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
