"""The routes that callers use. Hides FastAPI."""

import json
import re
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi import Request
from fastapi import Response
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

from gateway.calls import Caller
from gateway.calls import Refused
from gateway.calls import invalid
from gateway.gateway import Gateway

# Far more than any caller needs, and little enough to hold in memory.
_MAX_BODY_BYTES = 4 * 1024 * 1024


def create_app(gateway: Gateway) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncGenerator[None]:
        await gateway.start()
        yield
        await gateway.close()

    app = FastAPI(lifespan=lifespan, openapi_url=None, docs_url=None, redoc_url=None)

    def caller(request: Request) -> Caller:
        return gateway.identify(_gateway_key(request))

    @app.post("/v1/messages")
    async def messages(request: Request) -> Response:  # pyright: ignore[reportUnusedFunction]
        who = caller(request)
        if "anthropic-beta" in request.headers or request.url.query:
            raise invalid("The AI Gateway does not support beta features")
        version = request.headers.get("anthropic-version", "2023-06-01")
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", version):
            raise invalid("anthropic-version must be a date")
        answer = await gateway.ai_call(
            who,
            request.headers.get("order-attempt-id"),
            await _body(request),
            version,
        )
        return Response(
            answer.content, answer.status, answer.headers, "application/json"
        )

    @app.get("/spending")
    async def spending(request: Request) -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        who = caller(request)
        return {
            "caller": who.name,
            "spent_today_usd": format(await gateway.spent_today(who), "f"),
            "daily_limit_usd": format(who.daily_limit, "f"),
        }

    @app.get("/order-attempts/{order_attempt_id}/cost")
    async def order_attempt_cost(  # pyright: ignore[reportUnusedFunction]
        order_attempt_id: str, request: Request
    ) -> dict[str, str | int]:
        total = await gateway.order_attempt_cost(caller(request), order_attempt_id)
        return {
            "order_attempt_id": order_attempt_id,
            "ai_calls": total.calls,
            "input_tokens": total.usage.input_tokens,
            "cache_write_tokens": total.usage.cache_write_5m_tokens
            + total.usage.cache_write_1h_tokens,
            "cache_read_tokens": total.usage.cache_read_tokens,
            "output_tokens": total.usage.output_tokens,
            "cost_usd": format(total.cost, "f"),
        }

    @app.get("/health")
    async def health() -> dict[str, str]:  # pyright: ignore[reportUnusedFunction]
        return {"status": "ok"}

    def error(refused: Refused) -> JSONResponse:
        headers = {}
        if refused.retry is not None:
            headers["x-should-retry"] = str(refused.retry).lower()
        return JSONResponse(refused.body, refused.status, headers)

    @app.exception_handler(Refused)
    async def refused(_: Request, exception: Refused) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        return error(exception)

    @app.exception_handler(HTTPException)
    async def unsupported(_: Request, exception: HTTPException) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        kind = (
            "not_found_error"
            if exception.status_code == 404
            else "invalid_request_error"
        )
        message = "The AI Gateway does not support this request"
        return error(Refused(exception.status_code, kind, message))

    @app.exception_handler(Exception)
    async def failed(_: Request, __: Exception) -> JSONResponse:  # pyright: ignore[reportUnusedFunction]
        # The call may be paid for already, so the SDK must not send it again.
        return error(Refused(500, "api_error", "The AI Gateway failed", retry=False))

    return app


def _gateway_key(request: Request) -> str | None:
    """Where the Anthropic SDK puts an AI key. Older versions of it use `x-api-key`."""
    scheme, _, key = request.headers.get("authorization", "").partition(" ")
    if scheme == "Bearer":
        return key
    return request.headers.get("x-api-key")


async def _body(request: Request) -> object:
    body = bytearray()
    async for chunk in request.stream():
        body += chunk
        if len(body) > _MAX_BODY_BYTES:
            raise Refused(413, "request_too_large", "The request is too large")
    try:
        return json.loads(bytes(body))
    except (ValueError, RecursionError):
        raise invalid("The body must be JSON") from None
