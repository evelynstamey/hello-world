"""The Supplier's side of the Contract, so that a Python Supplier is one function.

Optional: a Supplier in another language only has to pass the Contract tests.
"""

import time
from collections.abc import Callable
from concurrent.futures import Future
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from uuid import uuid4

from fastapi import FastAPI
from fastapi import HTTPException

from contract import Delivery
from contract import OrderAttemptRequest
from contract import OrderAttemptResult
from contract import OrderAttemptStarted


@dataclass(frozen=True)
class Made:
    drawing: str
    evidence: str
    supplier_rounds: int = 1


def supplier_app(character: str, make: Callable[[str | None], Made]) -> FastAPI:
    """Serve `make(feedback)` as the Supplier of `character`.

    `make` may take as long as it likes, and fails the Order Attempt by raising. Order Attempts
    are kept in memory: after a restart they are unknown, which the Publisher counts as a failure.
    """
    app = FastAPI(title=f"Supplier of {character}")
    workers = ThreadPoolExecutor()
    attempts: dict[str, Future[Delivery]] = {}

    def deliver(feedback: str | None) -> Delivery:
        began = time.monotonic()
        made = make(feedback)
        return Delivery(
            character=character,
            drawing=made.drawing,
            evidence=made.evidence,
            seconds=time.monotonic() - began,
            supplier_rounds=made.supplier_rounds,
        )

    @app.post("/order-attempts", status_code=202)
    def start(request: OrderAttemptRequest) -> OrderAttemptStarted:  # pyright: ignore[reportUnusedFunction]
        attempt_id = uuid4().hex
        attempts[attempt_id] = workers.submit(deliver, request.feedback)
        return OrderAttemptStarted(id=attempt_id)

    @app.get("/order-attempts/{attempt_id}")
    def check(attempt_id: str) -> OrderAttemptResult:  # pyright: ignore[reportUnusedFunction]
        attempt = attempts.get(attempt_id)
        if attempt is None:
            raise HTTPException(404, "Unknown Order Attempt")
        if not attempt.done():
            return OrderAttemptResult(state="working")
        if error := attempt.exception():
            return OrderAttemptResult(
                state="failed", reason=str(error) or type(error).__name__
            )
        return OrderAttemptResult(state="delivered", delivery=attempt.result())

    return app
