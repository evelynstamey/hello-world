"""Identifies each caller, keeps it within its daily limit, and records what its calls cost."""

import asyncio
import hmac
import json
import logging
from collections.abc import Callable
from collections.abc import Mapping
from datetime import UTC
from datetime import datetime
from decimal import Decimal

from gateway import calls
from gateway.calls import AICall
from gateway.calls import Caller
from gateway.calls import Refused
from gateway.calls import Total
from gateway.forwarding import Answer
from gateway.forwarding import Forwarding
from gateway.records import Records

_log = logging.getLogger(__name__)


def _now() -> datetime:
    return datetime.now(UTC)


class Gateway:
    """Only one process may run it, so that a caller's calls can take turns."""

    def __init__(
        self,
        callers: Mapping[str, Caller],
        records: Records,
        forwarding: Forwarding,
        max_answer_tokens: int,
        clock: Callable[[], datetime] = _now,
    ):
        """`callers` maps each Gateway key to the caller that holds it."""
        self._callers = dict(callers)
        self._records, self._forwarding = records, forwarding
        self._max_answer_tokens = max_answer_tokens
        self._clock = clock
        # One call at a time for each caller, so that no burst passes its limit together.
        self._turns = {caller.name: asyncio.Lock() for caller in self._callers.values()}

    async def start(self) -> None:
        await self._records.create_tables()

    async def close(self) -> None:
        await self._forwarding.close()

    def identify(self, gateway_key: str | None) -> Caller:
        sent = (gateway_key or "").encode()
        for key, caller in self._callers.items():
            if hmac.compare_digest(sent, key.encode()):
                return caller
        raise Refused(401, "authentication_error", "Unknown Gateway key")

    async def ai_call(
        self,
        caller: Caller,
        order_attempt_header: str | None,
        request: object,
        version: str,
    ) -> Answer:
        forwarded = calls.prepare(request, self._max_answer_tokens)
        attempt_id = calls.order_attempt_id(caller, order_attempt_header)
        async with self._turns[caller.name]:
            if await self.spent_today(caller) >= caller.daily_limit:
                raise calls.spent_limit()
            answer = await self._forwarding.send(forwarded, version)
            try:
                content = json.loads(answer.content)
            except ValueError:
                content = None
            if calls.is_spent_workspace_limit(answer.status, content):
                _log.warning("Anthropic says that a spend limit is spent")
                raise calls.spent_limit()
            if answer.status in (401, 403):
                # The caller's own key is good, so it must not look as if it were not.
                _log.error("Anthropic refused the AI key with %s", answer.status)
                raise Refused(
                    502,
                    "api_error",
                    "Anthropic refused the AI Gateway's AI key",
                    retry=False,
                )
            if answer.status == 200:
                await self._record(caller, attempt_id, forwarded["model"], content)
        return answer

    async def spent_today(self, caller: Caller) -> Decimal:
        return await self._records.spent(caller.name, calls.start_of_day(self._clock()))

    async def order_attempt_cost(self, caller: Caller, order_attempt_id: str) -> Total:
        if caller.name != calls.PUBLISHER:
            raise Refused(
                403,
                "permission_error",
                "Only the Publisher may ask what an Order Attempt cost",
            )
        return await self._records.order_attempt(order_attempt_id)

    async def _record(
        self, caller: Caller, attempt_id: str | None, model: str, content: object
    ) -> None:
        match content:
            case {"usage": {"input_tokens": int(), "output_tokens": int()} as reported}:
                usage = calls.Usage.from_answer(reported)
                cost = calls.cost(model, usage, reported.get("inference_geo"))
            case _:
                _log.error("Anthropic's answer has no usage, so its cost is unknown")
                raise Refused(
                    502, "api_error", "Anthropic's answer has no usage", retry=False
                )
        await self._records.add(
            AICall(self._clock(), caller.name, attempt_id, model, usage, cost)
        )
