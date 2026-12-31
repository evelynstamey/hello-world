"""Runs QA and the Suppliers as plain processes, so the tests need no Docker.

`mise run up` uses Compose.
"""

import os
import subprocess
import sys
import time
import tomllib
from collections.abc import Callable
from collections.abc import Iterator
from collections.abc import Mapping
from collections.abc import Sequence
from contextlib import ExitStack
from contextlib import contextmanager
from contextlib import suppress
from pathlib import Path
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).parent
LOGS = ROOT / ".dev"


@contextmanager
def postgres(data: Path, port: int) -> Iterator[str]:
    """A private Postgres that keeps its files in `data`, an empty folder. Yields its URL."""
    options = ["-U", "postgres", "--auth=trust", "--locale=C", "--encoding=UTF8"]
    subprocess.run(
        ["initdb", "-D", data, *options], check=True, stdout=subprocess.DEVNULL
    )
    settings = ["-c", "listen_addresses=127.0.0.1", "-c", "unix_socket_directories="]
    # Without a locale, Postgres refuses to start on macOS.
    with _running(
        ["postgres", "-D", data, "-p", str(port), *settings], {"LC_ALL": "C"}
    ):
        ping = ["pg_isready", "-q", "-h", "127.0.0.1", "-p", str(port)]
        _wait_for(lambda: subprocess.run(ping).returncode == 0)
        yield f"postgresql://postgres@127.0.0.1:{port}/postgres"


def gateway_keys(secrets: Path) -> dict[str, Path]:
    """Made-up Gateway keys in `secrets`, one file for each caller.

    The callers are the Publisher, QA and each Supplier Seat that has no Stand-in.
    """
    seats = tomllib.loads((ROOT / "suppliers.toml").read_text())["seats"]
    real = [c for c, seat in seats.items() if seat["supplier"] != "stand-in"]
    keys = {c: secrets / f"gateway_key_{c.lower()}" for c in ["publisher", "qa", *real]}
    for caller, path in keys.items():
        path.write_text(f"made-up-{caller}")
    return keys


@contextmanager
def servers(
    config: Path, keys: Mapping[str, Path], wikipedia_url: str
) -> Iterator[None]:
    """QA and the Supplier for each Supplier Seat.

    QA and each Supplier that is not a Stand-in are told where the AI Gateway is, and where their
    Gateway keys are, which `keys` must hold. `wikipedia_url` is where the page for "L" is.
    """
    settings = tomllib.loads(config.read_text())
    qa = {"GATEWAY_URL": settings["gateway"], "GATEWAY_KEY_FILE": str(keys["qa"])}
    running = {settings["qa"]: _serve(settings["qa"], "qa.app:create_app", **qa)}
    for character, seat in settings["seats"].items():
        env = {"CHARACTER": character}
        if seat["supplier"] != "stand-in":
            env["GATEWAY_URL"] = settings["gateway"]
            env["GATEWAY_KEY_FILE"] = str(keys[character])
            env["WIKIPEDIA_URL"] = wikipedia_url
        # A Supplier named `a-b` is the package `a_b`, with a `create_app` factory.
        app = f"{seat['supplier'].replace('-', '_')}:create_app"
        running[seat["url"]] = _serve(seat["url"], app, **env)
    with ExitStack() as stack:
        for server in running.values():
            stack.enter_context(server)
        for url in running:
            _wait_for(lambda url=url: httpx.get(f"{url}/openapi.json").is_success)
        yield


def _serve(url: str, app: str, **env: str):
    options = ["--port", str(urlsplit(url).port), "--log-level", "warning"]
    factory = ["--factory"] if app.endswith("create_app") else []
    return _running([sys.executable, "-m", "uvicorn", app, *options, *factory], env)


@contextmanager
def _running(
    command: Sequence[str | Path], env: Mapping[str, str] | None = None
) -> Iterator[None]:
    LOGS.mkdir(parents=True, exist_ok=True)
    with (LOGS / "servers.log").open("a") as log:
        process = subprocess.Popen(
            command, env={**os.environ, **(env or {})}, stderr=log
        )
        try:
            yield
        finally:
            process.terminate()
            process.wait()


def _wait_for(ready: Callable[[], bool], seconds: float = 20) -> None:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        with suppress(httpx.TransportError):
            if ready():
                return
        time.sleep(0.1)
    raise TimeoutError(f"A server did not start. See {LOGS / 'servers.log'}")


@contextmanager
def gateway(
    url: str, database_url: str, keys: Mapping[str, Path], anthropic_url: str
) -> Iterator[None]:
    """The AI Gateway, with a made-up AI key, sending AI calls to `anthropic_url`.

    `keys` are the Gateway key files that `gateway_keys` made.
    """
    ai_key = keys["publisher"].with_name("ai_key")
    ai_key.write_text("made-up-ai_key")
    env = {
        "DATABASE_URL": database_url,
        "AI_KEY_FILE": str(ai_key),
        **{f"GATEWAY_KEY_{caller}_FILE": str(path) for caller, path in keys.items()},
        "DAILY_LIMIT": "1",
        "ANTHROPIC_URL": anthropic_url,
    }
    port = str(urlsplit(url).port)
    with _running([sys.executable, "-m", "gateway", "--port", port], env):
        _wait_for(lambda: httpx.get(f"{url}/health").is_success)
        yield


def publisher(
    config: Path, database_url: str, gateway_key: Path, *arguments: str
) -> None:
    command = [sys.executable, "-m", "publisher", "--config", config, *arguments]
    env = {"DATABASE_URL": database_url, "GATEWAY_KEY_FILE": str(gateway_key)}
    subprocess.run(command, check=True, env={**os.environ, **env})
