"""Remembers each AI call. Hides Postgres."""

from dataclasses import asdict
from dataclasses import fields
from datetime import datetime
from decimal import Decimal
from typing import Any
from typing import LiteralString

from psycopg import AsyncConnection
from psycopg.rows import DictRow
from psycopg.rows import dict_row

from gateway.calls import AICall
from gateway.calls import Total
from gateway.calls import Usage

_SCHEMA = (
    """
    CREATE TABLE IF NOT EXISTS ai_calls (
        id                    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        called_at             timestamptz NOT NULL,
        caller                text NOT NULL,
        order_attempt_id      text,
        model                 text NOT NULL,
        input_tokens          bigint NOT NULL,
        cache_write_5m_tokens bigint NOT NULL,
        cache_write_1h_tokens bigint NOT NULL,
        cache_read_tokens     bigint NOT NULL,
        output_tokens         bigint NOT NULL,
        cost_usd              numeric NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ai_calls_by_day ON ai_calls (caller, called_at)",
    "CREATE INDEX IF NOT EXISTS ai_calls_by_attempt ON ai_calls (order_attempt_id)",
)

_TOTAL: LiteralString = """
SELECT count(*) AS calls,
       coalesce(sum(cost_usd), 0) AS cost,
       coalesce(sum(input_tokens), 0) AS input_tokens,
       coalesce(sum(cache_write_5m_tokens), 0) AS cache_write_5m_tokens,
       coalesce(sum(cache_write_1h_tokens), 0) AS cache_write_1h_tokens,
       coalesce(sum(cache_read_tokens), 0) AS cache_read_tokens,
       coalesce(sum(output_tokens), 0) AS output_tokens
FROM ai_calls
"""


class Records:
    """Connects for each question, so that a restart of Postgres needs nothing else."""

    def __init__(self, database_url: str, password: str | None):
        self._url, self._password = database_url, password

    async def create_tables(self) -> None:
        async with await self._connect() as connection:
            for statement in _SCHEMA:
                await connection.execute(statement)

    async def add(self, call: AICall) -> None:
        async with await self._connect() as connection:
            await connection.execute(
                "INSERT INTO ai_calls (called_at, caller, order_attempt_id, model, "
                "input_tokens, cache_write_5m_tokens, cache_write_1h_tokens, "
                "cache_read_tokens, output_tokens, cost_usd) VALUES (%(called_at)s, "
                "%(caller)s, %(order_attempt_id)s, %(model)s, %(input_tokens)s, "
                "%(cache_write_5m_tokens)s, %(cache_write_1h_tokens)s, "
                "%(cache_read_tokens)s, %(output_tokens)s, %(cost)s)",
                {**asdict(call), **asdict(call.usage)},
            )

    async def spent(self, caller: str, since: datetime) -> Decimal:
        total = await self._total(
            _TOTAL + "WHERE caller = %s AND called_at >= %s", (caller, since)
        )
        return total.cost

    async def order_attempt(self, order_attempt_id: str) -> Total:
        return await self._total(
            _TOTAL + "WHERE order_attempt_id = %s", (order_attempt_id,)
        )

    async def _total(self, query: LiteralString, values: tuple[Any, ...]) -> Total:
        async with await self._connect() as connection:
            row = await (await connection.execute(query, values)).fetchone()
        assert row  # an aggregate always has one row
        usage = Usage(**{field.name: int(row[field.name]) for field in fields(Usage)})
        return Total(row["calls"], usage, row["cost"])

    async def _connect(self) -> AsyncConnection[DictRow]:
        return await AsyncConnection[DictRow].connect(
            self._url,
            password=self._password,
            autocommit=True,
            row_factory=dict_row,
            connect_timeout=5,
        )
