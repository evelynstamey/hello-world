"""Wires the Publisher together from suppliers.toml and runs it."""

import argparse
import os
import tomllib
from datetime import timedelta
from pathlib import Path

from langgraph.checkpoint.postgres import PostgresSaver
from psycopg import Connection
from psycopg.rows import DictRow
from psycopg.rows import dict_row
from pydantic import BaseModel

from publisher import Publisher
from publisher.clients import HttpGateway
from publisher.clients import HttpQA
from publisher.clients import HttpSupplier
from publisher.fulfilment import Fulfilment
from publisher.ledger import Ledger
from publisher.orders import positions
from publisher.site import CloudflarePages
from publisher.site import Folder
from publisher.site import Home
from publisher.site import Site


class SupplierSeat(BaseModel):
    supplier: str
    url: str
    time_limit: float


class Settings(BaseModel):
    greeting: str
    publish_to: Path
    order_attempts: int
    order_age_limit: float
    qa: str
    gateway: str
    seats: dict[str, SupplierSeat]


def secret(name: str) -> str | None:
    """The contents of the file that the variable `name`_FILE points at, if it is set."""
    path = os.environ.get(f"{name}_FILE")
    return Path(path).read_text().strip() if path else None


def home(folder: Path) -> Home:
    """Cloudflare Pages if a project is named, as in production. Otherwise `folder`."""
    if not (project := os.environ.get("CLOUDFLARE_PAGES_PROJECT")):
        return Folder(folder)
    account_id = secret("CLOUDFLARE_ACCOUNT_ID")
    api_token = secret("CLOUDFLARE_API_TOKEN")
    if not (account_id and api_token):
        raise SystemExit("CLOUDFLARE_PAGES_PROJECT is set, but a secret is missing")
    return CloudflarePages(folder / "uploaded", project, account_id, api_token)


def build(
    settings: Settings,
    database_url: str,
    database_password: str | None,
    gateway_key: str,
) -> Publisher:
    if (
        missing := {p.character for p in positions(settings.greeting)}
        - settings.seats.keys()
    ):
        raise SystemExit(
            f"These Supplier Seats have no Supplier: {', '.join(sorted(missing))}"
        )
    connection = Connection[DictRow].connect(
        database_url,
        password=database_password,
        autocommit=True,
        row_factory=dict_row,
    )
    checkpointer = PostgresSaver(connection)
    checkpointer.setup()
    suppliers = {
        character: HttpSupplier(seat.supplier, seat.url, seat.time_limit)
        for character, seat in settings.seats.items()
    }
    return Publisher(
        settings.greeting,
        Ledger(connection, settings.greeting),
        Fulfilment(
            suppliers, HttpQA(settings.qa), settings.order_attempts, checkpointer
        ),
        Site(home(settings.publish_to), settings.greeting),
        HttpGateway(settings.gateway, gateway_key),
        timedelta(seconds=settings.order_age_limit),
    )


def main() -> None:
    parser = argparse.ArgumentParser(prog="publisher")
    parser.add_argument("--config", type=Path, default="suppliers.toml")
    commands = parser.add_subparsers(dest="command", required=True)
    order = commands.add_parser(
        "order", help="submit a Bulk Order, or Orders for some Positions"
    )
    order.add_argument("positions", type=int, nargs="*")
    commands.add_parser("work", help="fulfil Orders until none are open")
    args = parser.parse_args()

    settings = Settings.model_validate(tomllib.loads(args.config.read_text()))
    if not (gateway_key := secret("GATEWAY_KEY")):
        raise SystemExit("GATEWAY_KEY_FILE must name the file with the Gateway key")
    publisher = build(
        settings,
        os.environ["DATABASE_URL"],
        secret("DATABASE_PASSWORD"),
        gateway_key,
    )
    if args.command == "order":
        publisher.submit(args.positions or None)
    else:
        publisher.work_until_done()


if __name__ == "__main__":
    main()
