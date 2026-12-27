"""The vocabulary and rules of the AI Gateway: who calls, what it may ask, and what it costs."""

import re
from dataclasses import dataclass
from datetime import UTC
from datetime import datetime
from decimal import Decimal
from typing import Any

PUBLISHER = "publisher"
QA = "qa"


@dataclass(frozen=True)
class Caller:
    """QA, the Publisher, or the Supplier Seat of the one Character that is its name."""

    name: str
    daily_limit: Decimal

    def __post_init__(self):
        if self.name not in (QA, PUBLISHER) and len(self.name) != 1:
            raise ValueError(
                f"A caller is {QA}, {PUBLISHER} or one Character, not {self.name!r}"
            )

    @property
    def is_supplier_seat(self) -> bool:
        return self.name not in (QA, PUBLISHER)


class Refused(Exception):
    """An error for the caller, in the shape of Anthropic's, so that its SDK understands it."""

    def __init__(
        self,
        status: int,
        kind: str,
        message: str,
        *,
        retry: bool | None = None,
        error_code: str | None = None,
    ):
        super().__init__(message)
        self.status, self.kind, self.message = status, kind, message
        self.retry, self.error_code = retry, error_code

    @property
    def body(self) -> dict[str, Any]:
        error: dict[str, Any] = {"type": self.kind, "message": self.message}
        if self.error_code:
            error["details"] = {"error_code": self.error_code}
        return {"type": "error", "error": error}


def invalid(message: str) -> Refused:
    return Refused(400, "invalid_request_error", message)


def spent_limit() -> Refused:
    """The one error for a spent limit, the caller's or the workspace's."""
    return Refused(
        429,
        "rate_limit_error",
        "The limit for AI calls is spent",
        retry=False,
        # Anthropic's code for its own spent cap, so the SDK raises the matching class.
        error_code="enforced_spend_limit_reached",
    )


def is_spent_workspace_limit(status: int, answer: object) -> bool:
    """Whether Anthropic's error says that a spend limit is spent.

    A limit set on a workspace or organization is a 400, told apart from a faulty request only
    by how its message starts. The cap of the organization's usage tier is a 429 with a code.
    """
    match status, answer:
        case 400, {"error": {"message": str(message)}}:
            return message.startswith("You have reached your specified")
        case 429, {"error": {"details": {"error_code": code}}}:
            return code == "enforced_spend_limit_reached"
        case _:
            return False


# Everything that changes the price, or lets Anthropic do more than answer, is left out.
_FIELDS = {
    "model",
    "max_tokens",
    "messages",
    "system",
    "stop_sequences",
    "temperature",
    "top_p",
    "top_k",
    "thinking",
    "output_config",
    "tools",
    "tool_choice",
    "cache_control",
    "stream",
}


def prepare(request: object, max_answer_tokens: int) -> dict[str, Any]:
    """The request to forward to Anthropic, with the length of its answer capped."""
    if not isinstance(request, dict):
        raise invalid("The body must be a JSON object")
    if unknown := sorted(request.keys() - _FIELDS):
        raise invalid(f"The AI Gateway does not support: {', '.join(unknown)}")
    if request.get("stream", False) is not False:
        raise invalid("The AI Gateway does not support streaming")
    model = request.get("model")
    if not isinstance(model, str) or model not in PRICES:
        raise invalid(f"The AI Gateway has no price for the model {model!r}")
    max_tokens = request.get("max_tokens")
    if type(max_tokens) is not int or max_tokens < 1:
        raise invalid("max_tokens must be a positive whole number")
    messages = request.get("messages")
    if not isinstance(messages, list):
        raise invalid("messages must be a list")
    tools = request.get("tools", [])
    if not isinstance(tools, list) or not all(
        isinstance(tool, dict) and tool.get("type") in (None, "custom")
        for tool in tools
    ):
        # Anthropic's own tools reach the internet or cost more than their tokens.
        raise invalid("The AI Gateway supports only tools that the caller runs itself")
    for message in messages:
        if isinstance(message, dict):
            _refuse_fetched_content(message.get("content"))
    _refuse_fetched_content(request.get("system"))
    forwarded = {**request, "max_tokens": min(max_tokens, max_answer_tokens)}
    forwarded.pop("stream", None)
    return forwarded


def _refuse_fetched_content(content: object) -> None:
    """Refuse content that Anthropic would fetch from a URL or from an uploaded file."""
    if not isinstance(content, list):
        return
    for block in content:
        if not isinstance(block, dict):
            continue
        source = block.get("source")
        if "file_id" in block or (
            isinstance(source, dict) and source.get("type") in ("url", "file")
        ):
            raise invalid("Content must be in the request, not at a URL or in a file")
        if isinstance(source, dict):
            _refuse_fetched_content(source.get("content"))
        _refuse_fetched_content(block.get("content"))


def order_attempt_id(caller: Caller, header: str | None) -> str | None:
    """The Order Attempt ID to record. Only a Supplier Seat has one, and must send it."""
    if not caller.is_supplier_seat:
        return None
    if header is None or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", header):
        raise invalid(
            "A Supplier must send its Order Attempt ID in the Order-Attempt-Id header"
        )
    return header


@dataclass(frozen=True)
class Usage:
    """The tokens of one AI call. `input_tokens` leaves out the cached ones."""

    input_tokens: int = 0
    cache_write_5m_tokens: int = 0
    cache_write_1h_tokens: int = 0
    cache_read_tokens: int = 0
    output_tokens: int = 0

    @classmethod
    def from_answer(cls, usage: dict[str, Any]) -> "Usage":
        written = usage.get("cache_creation_input_tokens") or 0
        five_minutes = (usage.get("cache_creation") or {}).get(
            "ephemeral_5m_input_tokens"
        ) or 0
        return cls(
            input_tokens=int(usage["input_tokens"]),
            cache_write_5m_tokens=five_minutes,
            # Anything not said to last five minutes is charged at the higher price.
            cache_write_1h_tokens=written - five_minutes,
            cache_read_tokens=usage.get("cache_read_input_tokens") or 0,
            output_tokens=int(usage["output_tokens"]),
        )

    @property
    def prompt_tokens(self) -> int:
        return (
            self.input_tokens
            + self.cache_write_5m_tokens
            + self.cache_write_1h_tokens
            + self.cache_read_tokens
        )


@dataclass(frozen=True)
class Price:
    """Dollars for a million tokens of each kind."""

    input: Decimal
    cache_write_5m: Decimal
    cache_write_1h: Decimal
    cache_read: Decimal
    output: Decimal

    @classmethod
    def per_million(cls, *dollars: str) -> "Price":
        return cls(*map(Decimal, dollars))


# Checked against https://platform.claude.com/docs/en/about-claude/pricing in December 2026.
# Columns: input, 5-minute cache write, 1-hour cache write, cache read, output.
PRICES = {
    "claude-haiku-5-5": Price.per_million("0.10", "0.125", "0.20", "0.01", "0.50"),
    "claude-sonnet-5-6": Price.per_million("2", "2.50", "4", "0.10", "10"),
    "claude-opus-5-6": Price.per_million("4", "5", "8", "0.20", "20"),
}
# Haiku 5.5 charges more for the whole call when its prompt is longer than this.
_LONG_PROMPT = 100_000
_LONG_PRICES = {
    "claude-haiku-5-5": Price.per_million("0.50", "0.625", "1", "0.05", "2.50"),
}


def cost(model: str, usage: Usage, inference_geo: str | None) -> Decimal:
    """What one AI call cost, in dollars."""
    price = PRICES[model]
    if usage.prompt_tokens > _LONG_PROMPT:
        price = _LONG_PRICES.get(model, price)
    dollars = (
        usage.input_tokens * price.input
        + usage.cache_write_5m_tokens * price.cache_write_5m
        + usage.cache_write_1h_tokens * price.cache_write_1h
        + usage.cache_read_tokens * price.cache_read
        + usage.output_tokens * price.output
    ) / 1_000_000
    # A workspace can default to inference in the US, which costs a tenth more.
    return dollars * Decimal("1.1") if inference_geo == "us" else dollars


@dataclass(frozen=True)
class AICall:
    """What the AI Gateway records about one call."""

    called_at: datetime
    caller: str
    order_attempt_id: str | None
    model: str
    usage: Usage
    cost: Decimal


@dataclass(frozen=True)
class Total:
    """Some AI calls added up."""

    calls: int
    usage: Usage
    cost: Decimal


def start_of_day(moment: datetime) -> datetime:
    """The midnight UTC before `moment`, when the daily limits start again."""
    return moment.astimezone(UTC).replace(hour=0, minute=0, second=0, microsecond=0)
