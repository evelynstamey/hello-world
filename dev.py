"""Runs every Silo on this machine: `uv run dev.py`. The end-to-end test uses it too."""

import os
import signal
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
    """A private Postgres whose files live in `data`. Yields its URL."""
    if not (data / "PG_VERSION").exists():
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


@contextmanager
def silos(config: Path) -> Iterator[None]:
    """QA, and a Stand-in for each Port that names one."""
    settings = tomllib.loads(config.read_text())
    servers = {settings["qa"]: _serve(settings["qa"], "qa.app:app")}
    for character, port in settings["ports"].items():
        if port["supplier"] == "stand-in":
            servers[port["url"]] = _serve(
                port["url"], "stand_in:create_app", CHARACTER=character
            )
    with ExitStack() as stack:
        for server in servers.values():
            stack.enter_context(server)
        for url in servers:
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
    with (LOGS / "silos.log").open("a") as log:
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
    raise TimeoutError(f"A Silo did not start. See {LOGS / 'silos.log'}")


def publisher(config: Path, database_url: str, *arguments: str) -> None:
    command = [sys.executable, "-m", "publisher", "--config", config, *arguments]
    subprocess.run(
        command, check=True, env={**os.environ, "DATABASE_URL": database_url}
    )


if __name__ == "__main__":
    signal.signal(
        signal.SIGTERM, lambda *_: sys.exit()
    )  # so that every Silo is stopped too
    config = ROOT / "ports.toml"
    with postgres(ROOT / ".dev/postgres", 54329) as database_url, silos(config):
        publisher(config, database_url, "order")
        publisher(config, database_url, "work")
        print("The Greeting is published. Press Ctrl-C to stop.")
        page = ROOT / "page"
        with (
            _running([page / "node_modules/.bin/vite", page]),
            suppress(KeyboardInterrupt),
        ):
            signal.pause()
