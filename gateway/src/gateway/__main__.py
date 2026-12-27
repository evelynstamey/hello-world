"""Wires the AI Gateway together from its environment and serves it. docs/gateway.md lists it."""

import argparse
import logging
import os
import re
from collections.abc import Mapping
from decimal import Decimal
from decimal import InvalidOperation
from pathlib import Path

import uvicorn

from gateway.calls import Caller
from gateway.forwarding import Forwarding
from gateway.gateway import Gateway
from gateway.records import Records
from gateway.web import create_app


def secret(name: str) -> str | None:
    """The contents of the file that the variable `name`_FILE points at, if it is set."""
    path = os.environ.get(f"{name}_FILE")
    return Path(path).read_text().strip() if path else None


def key(name: str) -> str:
    """A secret that can be sent in a header. The errors never show it."""
    value = secret(name)
    if not value or not re.fullmatch(r"[!-~]+", value):
        raise SystemExit(f"{name}_FILE must name a file that holds one key")
    return value


def dollars(name: str, environment: Mapping[str, str]) -> Decimal:
    try:
        amount = Decimal(environment[name])
    except (KeyError, InvalidOperation):
        raise SystemExit(f"{name} must be a number of dollars") from None
    if not (amount.is_finite() and amount >= 0):
        raise SystemExit(f"{name} must be a number of dollars")
    return amount


def callers(environment: Mapping[str, str]) -> dict[str, Caller]:
    """One caller for each GATEWAY_KEY_<caller>_FILE, by its Gateway key.

    DAILY_LIMIT_<caller> gives one caller a limit other than DAILY_LIMIT.
    """
    names = [
        found[1]
        for variable in environment
        if (found := re.fullmatch(r"GATEWAY_KEY_(.+)_FILE", variable))
    ]
    if not names:
        raise SystemExit("No GATEWAY_KEY_<caller>_FILE is set")
    limits = {
        variable.removeprefix("DAILY_LIMIT_")
        for variable in environment
        if variable.startswith("DAILY_LIMIT_")
    }
    if stray := sorted(limits - set(names)):
        raise SystemExit(
            f"These have a daily limit but no Gateway key: {', '.join(stray)}"
        )
    result: dict[str, Caller] = {}
    for name in names:
        limit = f"DAILY_LIMIT_{name}" if name in limits else "DAILY_LIMIT"
        gateway_key = key(f"GATEWAY_KEY_{name}")
        if gateway_key in result:
            raise SystemExit("Two callers have the same Gateway key")
        try:
            result[gateway_key] = Caller(name, dollars(limit, environment))
        except ValueError as error:
            raise SystemExit(str(error)) from None
    return result


def build() -> Gateway:
    if not (database_url := os.environ.get("DATABASE_URL")):
        raise SystemExit("DATABASE_URL is not set")
    url = os.environ.get("ANTHROPIC_URL", "https://api.anthropic.com")
    return Gateway(
        callers(os.environ),
        Records(database_url, secret("DATABASE_PASSWORD")),
        Forwarding(url, key("AI_KEY")),
        int(os.environ.get("MAX_ANSWER_TOKENS", "4096")),
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="gateway")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()
    logging.basicConfig(
        level=logging.INFO, format="%(levelname)s %(name)s: %(message)s"
    )
    # One worker, because a caller's calls take turns in memory.
    uvicorn.run(create_app(build()), host=args.host, port=args.port, workers=1)


if __name__ == "__main__":
    main()
