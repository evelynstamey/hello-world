"""Everything goes through the AI Gateway's routes, mostly by way of Anthropic's own SDK.

Postgres and HTTP are real. Anthropic is a fake, so no test spends money or needs an AI key.
"""

import json
import logging
import os
import subprocess
import sys
import threading
import time
from collections import deque
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import UTC
from datetime import datetime
from datetime import timedelta
from decimal import Decimal
from http.server import BaseHTTPRequestHandler
from http.server import ThreadingHTTPServer
from uuid import uuid4

import anthropic
import httpx
import psycopg
import pytest
import uvicorn

from gateway import calls
from gateway.__main__ import callers
from gateway.calls import Caller
from gateway.forwarding import Forwarding
from gateway.gateway import Gateway
from gateway.records import Records
from gateway.web import create_app

AI_KEY = "sk-ant-the-ai-key"
KEYS = {name: f"key-of-{name}" for name in ("l", "W", "qa", "publisher")}
MODEL = "claude-haiku-5-5"
ASK = {
    "model": MODEL,
    "max_tokens": 100,
    "messages": [{"role": "user", "content": "Which letter?"}],
}


@pytest.fixture(autouse=True)
def no_anthropic_settings(monkeypatch):
    """Keeps the SDK from reading this laptop's own settings."""
    for name in list(os.environ):
        if name.startswith("ANTHROPIC_"):
            monkeypatch.delenv(name)


class FakeAnthropic:
    """Answers each call with the next of `answers`, then with 1,000 tokens each way."""

    def __init__(self):
        self.answers: deque[tuple[int, object, dict[str, str]]] = deque()
        self.requests: list[dict] = []
        self.headers: list[dict[str, str]] = []
        self.delay = 0.0

    def message(self, **usage):
        return {
            "id": "msg_1",
            "type": "message",
            "role": "assistant",
            "model": MODEL,
            "content": [{"type": "text", "text": "L"}],
            "stop_reason": "end_turn",
            "stop_sequence": None,
            "usage": {"input_tokens": 1000, "output_tokens": 1000, **usage},
        }

    def error(self, status, kind, message, headers=None, **details):
        error = {"type": kind, "message": message}
        if details:
            error["details"] = details
        self.answers.append((status, {"type": "error", "error": error}, headers or {}))

    @contextmanager
    def serve(self) -> Iterator[str]:
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers["content-length"])
                fake.requests.append(json.loads(self.rfile.read(length)))
                fake.headers.append({k.lower(): v for k, v in self.headers.items()})
                time.sleep(fake.delay)
                status, body, headers = (
                    fake.answers.popleft()
                    if fake.answers
                    else (200, fake.message(), {})
                )
                content = json.dumps(body).encode()
                self.send_response(status)
                for name, value in headers.items():
                    self.send_header(name, value)
                self.send_header("content-length", str(len(content)))
                self.end_headers()
                self.wfile.write(content)

            def log_message(self, format, *args):
                pass

        with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
            threading.Thread(target=server.serve_forever, daemon=True).start()
            yield f"http://127.0.0.1:{server.server_port}"
            server.shutdown()


@pytest.fixture
def records_url(database_url):
    """A database of its own for each test."""
    name = f"gateway_{uuid4().hex}"
    with psycopg.connect(database_url, autocommit=True) as connection:
        connection.execute(f"CREATE DATABASE {name}")  # pyright: ignore[reportArgumentType, reportCallIssue]
    return database_url.rsplit("/", 1)[0] + f"/{name}"


class Running:
    """An AI Gateway on a real port, with a clock that the test sets."""

    def __init__(self, url, fake, records_url):
        self.url, self.fake, self.records_url = url, fake, records_url
        self.now = datetime(2027, 1, 15, 12, tzinfo=UTC)
        self.sent: list[str] = []  # what the SDK sent, retries included

    def sdk(self, name="l", attempt="attempt-1", **options):
        headers = {"Order-Attempt-Id": attempt} if attempt else {}
        return anthropic.Anthropic(
            base_url=self.url,
            api_key=KEYS[name],
            default_headers=headers,
            http_client=anthropic.DefaultHttpxClient(
                event_hooks={"request": [lambda r: self.sent.append(str(r.url))]}
            ),
            **options,
        )

    def ask(self, name="l", attempt="attempt-1", **request):
        return self.sdk(name, attempt).messages.create(**{**ASK, **request})  # pyright: ignore

    def post(self, body, name="l", headers=None):
        return httpx.post(
            f"{self.url}/v1/messages",
            content=body if isinstance(body, bytes) else json.dumps(body),
            headers={
                "x-api-key": KEYS[name],
                "order-attempt-id": "attempt-1",
                **(headers or {}),
            },
        )

    def get(self, path, name):
        return httpx.get(f"{self.url}{path}", headers={"x-api-key": KEYS[name]})

    def cost(self, attempt):
        return self.get(f"/order-attempts/{attempt}/cost", "publisher").json()

    def spent(self, name):
        return Decimal(self.get("/spending", name).json()["spent_today_usd"])

    def recorded(self):
        with psycopg.connect(self.records_url) as connection:
            return connection.execute(
                "SELECT caller, order_attempt_id, model, input_tokens, output_tokens, "
                "cost_usd FROM ai_calls ORDER BY id"
            ).fetchall()


@pytest.fixture
def start(free_port, records_url):
    """Starts an AI Gateway with these daily limits, in dollars."""
    fake = FakeAnthropic()
    stops = []

    def start(limit="1", max_answer_tokens=4096, anthropic_url=None, **limits):
        port = free_port()
        running = Running(f"http://127.0.0.1:{port}", fake, records_url)
        holders = {
            key: Caller(name, Decimal(limits.get(name, limit)))
            for name, key in KEYS.items()
        }
        gateway = Gateway(
            holders,
            Records(records_url, None),
            Forwarding(anthropic_url or upstream, AI_KEY),
            max_answer_tokens,
            lambda: running.now,
        )
        server = uvicorn.Server(
            uvicorn.Config(create_app(gateway), port=port, log_config=None)
        )
        thread = threading.Thread(target=server.run)
        thread.start()
        stops.append((server, thread))
        while not server.started:
            assert thread.is_alive(), "The AI Gateway did not start"
            time.sleep(0.01)
        return running

    with fake.serve() as upstream:
        yield start
        for server, thread in stops:
            server.should_exit = True
            thread.join()


def test_a_call_reaches_anthropic_with_the_ai_key_and_comes_back(start):
    gateway = start()

    answer = gateway.ask()

    assert answer.content[0].type == "text" and answer.content[0].text == "L"
    assert gateway.fake.requests == [ASK]
    sent = gateway.fake.headers[0]
    assert sent["authorization"] == f"Bearer {AI_KEY}"
    assert "x-api-key" not in sent
    assert sent["anthropic-version"] >= "2023-06-01"
    assert KEYS["l"] not in str(sent)
    assert "order-attempt-id" not in sent


def test_each_call_is_recorded_with_its_cost(start):
    gateway = start()

    gateway.ask()

    # 1,000 tokens in at $0.10 and 1,000 out at $0.50 for a million.
    assert gateway.recorded() == [
        ("l", "attempt-1", MODEL, 1000, 1000, Decimal("0.0006"))
    ]


def test_the_publisher_learns_what_an_order_attempt_cost(start):
    gateway = start()
    usage = {
        "cache_creation_input_tokens": 3000,
        "cache_read_input_tokens": 10_000,
        "cache_creation": {
            "ephemeral_5m_input_tokens": 1000,
            "ephemeral_1h_input_tokens": 2000,
        },
    }
    gateway.fake.answers.append((200, gateway.fake.message(**usage), {}))
    gateway.ask(attempt="first")
    gateway.ask(attempt="first")
    gateway.ask("W", attempt="second")

    assert gateway.cost("first") == {
        "order_attempt_id": "first",
        "ai_calls": 2,
        "input_tokens": 2000,
        "cache_write_tokens": 3000,
        "cache_read_tokens": 10_000,
        "output_tokens": 2000,
        "cost_usd": "0.001825",
    }
    assert gateway.cost("never")["cost_usd"] == "0"
    assert gateway.cost("never")["ai_calls"] == 0


def test_only_the_publisher_may_ask_what_an_order_attempt_cost(start):
    gateway = start()

    for name in ("l", "qa"):
        response = gateway.get("/order-attempts/attempt-1/cost", name)
        assert response.status_code == 403


def test_a_caller_learns_only_its_own_spending(start):
    gateway = start(l="0.03")
    gateway.ask("W")

    assert gateway.get("/spending", "l").json() == {
        "caller": "l",
        "spent_today_usd": "0",
        "daily_limit_usd": "0.03",
    }
    assert gateway.spent("W") == Decimal("0.0006")


def test_qa_and_the_publisher_need_no_order_attempt_id_and_none_counts(start):
    gateway = start()

    gateway.ask("qa", attempt=None)
    gateway.ask("publisher", attempt="attempt-1")

    assert [row[:2] for row in gateway.recorded()] == [
        ("qa", None),
        ("publisher", None),
    ]
    assert gateway.cost("attempt-1")["ai_calls"] == 0


@pytest.mark.parametrize("attempt", [None, "", "two words", "x" * 129])
def test_a_supplier_without_a_usable_order_attempt_id_is_refused(start, attempt):
    gateway = start()

    with pytest.raises(anthropic.BadRequestError, match="Order-Attempt-Id"):
        gateway.ask(attempt=attempt)

    assert gateway.fake.requests == []


@pytest.mark.parametrize(
    "change",
    [
        {"model": "claude-sonnet-5-6"},
        {"model": "claude-opus-5-6"},
        {"model": None},
        {"stream": True},
        {"speed": "fast"},
        {"inference_geo": "us"},
        {"service_tier": "auto"},
        {"mcp_servers": []},
        {"max_tokens": 0},
        {"max_tokens": "100"},
        {"messages": "Which letter?"},
        {"tools": [{"type": "web_search_20260318", "name": "web_search"}]},
        {
            "messages": [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "tool_result",
                            "tool_use_id": "1",
                            "content": [
                                {
                                    "type": "image",
                                    "source": {"type": "url", "url": "http://a.test"},
                                }
                            ],
                        }
                    ],
                }
            ]
        },
        {"system": [{"type": "document", "source": {"type": "file", "file_id": "1"}}]},
    ],
)
def test_anything_else_is_refused_before_it_reaches_anthropic(start, change):
    gateway = start()

    response = gateway.post({**ASK, **change})

    assert response.status_code == 400
    assert response.json()["error"]["type"] == "invalid_request_error"
    assert gateway.fake.requests == []


def test_other_routes_headers_and_bodies_are_refused(start):
    gateway = start()

    assert gateway.post(b"not JSON").status_code == 400
    assert gateway.post([ASK]).status_code == 400
    assert gateway.post(b" " * (5 * 1024 * 1024)).status_code == 413
    assert gateway.post(ASK, headers={"anthropic-beta": "x"}).status_code == 400
    assert gateway.post(ASK, headers={"anthropic-version": "new"}).status_code == 400
    for path in ("/v1/messages/count_tokens", "/openapi.json", "/docs"):
        assert gateway.get(path, "l").json()["error"]["type"] == "not_found_error"
    assert gateway.get("/v1/messages", "l").status_code == 405
    assert gateway.get("/health", "l").status_code == 200
    assert gateway.fake.requests == []


def test_an_unknown_gateway_key_is_refused(start):
    gateway = start()

    for key in (
        {},
        {"x-api-key": AI_KEY},
        {"x-api-key": "key-of-ll"},
        {"authorization": "Bearer key-of-ll"},
        {"authorization": KEYS["l"]},
    ):
        response = httpx.post(f"{gateway.url}/v1/messages", json=ASK, headers=key)
        assert response.status_code == 401
    assert httpx.get(f"{gateway.url}/spending").status_code == 401
    assert gateway.fake.requests == []


def test_a_gateway_key_is_also_taken_from_x_api_key(start):
    gateway = start()

    assert gateway.post(ASK).status_code == 200  # `post` sends x-api-key
    bearer = {"authorization": f"Bearer {KEYS['qa']}"}
    response = httpx.get(f"{gateway.url}/spending", headers=bearer)
    assert response.json()["caller"] == "qa"


def test_a_request_for_too_long_an_answer_is_refused(start):
    gateway = start(max_answer_tokens=50)

    with pytest.raises(anthropic.BadRequestError, match="at most 50"):
        gateway.ask(max_tokens=51)

    assert gateway.fake.requests == []
    assert gateway.recorded() == []
    gateway.ask(max_tokens=50)
    assert gateway.fake.requests[0]["max_tokens"] == 50


def test_tools_that_the_caller_runs_itself_are_forwarded(start):
    gateway = start()
    tool = {"name": "draw", "input_schema": {"type": "object"}}

    gateway.ask(tools=[tool])

    assert gateway.fake.requests[0]["tools"] == [tool]


def test_a_spent_daily_limit_is_refused_once_until_midnight_utc(start):
    gateway = start(limit="0.001")
    gateway.ask()  # $0.0006
    gateway.ask()  # passes the limit by a little
    gateway.sent.clear()

    with pytest.raises(anthropic.EnforcedSpendLimitReachedError):
        gateway.ask()

    assert len(gateway.sent) == 1  # the SDK did not send it again
    assert len(gateway.fake.requests) == 2
    gateway.ask("W")  # one caller's limit is not another's

    gateway.now = datetime(2027, 1, 15, 23, 59, tzinfo=UTC)
    with pytest.raises(anthropic.RateLimitError):
        gateway.ask()
    gateway.now += timedelta(minutes=1)
    gateway.ask()
    assert gateway.spent("l") == Decimal("0.0006")


def test_calls_sent_together_cannot_all_pass_the_limit(start):
    gateway = start(limit="0.0006")
    gateway.fake.delay = 0.1

    with ThreadPoolExecutor() as together:
        statuses = list(together.map(lambda _: gateway.post(ASK).status_code, range(5)))

    assert sorted(statuses) == [200, 429, 429, 429, 429]


@pytest.mark.parametrize(
    ("status", "kind", "message", "details"),
    [
        (
            400,
            "invalid_request_error",
            "You have reached your specified workspace API usage limits.",
            {},
        ),
        (
            400,
            "invalid_request_error",
            "You have reached your specified API usage limits.",
            {},
        ),
        (
            429,
            "rate_limit_error",
            "You have reached your API usage limits: ...",
            {"error_code": "enforced_spend_limit_reached"},
        ),
    ],
)
def test_a_spent_workspace_limit_is_the_same_error(
    start, status, kind, message, details
):
    own = start(limit="0")
    with pytest.raises(anthropic.EnforcedSpendLimitReachedError) as callers_limit:
        own.ask()
    gateway = start()
    gateway.fake.error(status, kind, message, **details)

    with pytest.raises(anthropic.EnforcedSpendLimitReachedError) as workspace_limit:
        gateway.ask()

    assert workspace_limit.value.body == callers_limit.value.body
    assert workspace_limit.value.response.headers["x-should-retry"] == "false"
    assert len(gateway.sent) == 1
    assert gateway.recorded() == []


def test_other_errors_from_anthropic_reach_the_caller_without_the_workspaces(start):
    gateway = start()
    shared = {
        "request-id": "req_1",
        "anthropic-organization-id": "org",
        "anthropic-ratelimit-tokens-remaining": "5",
    }
    gateway.fake.error(400, "invalid_request_error", "messages: too short", shared)

    with pytest.raises(anthropic.BadRequestError, match="too short") as error:
        gateway.ask()

    headers = error.value.response.headers
    assert headers["request-id"] == "req_1"
    assert "anthropic-organization-id" not in headers
    assert "anthropic-ratelimit-tokens-remaining" not in headers
    assert gateway.recorded() == []


def test_the_sdk_tries_an_overloaded_anthropic_again(start):
    gateway = start()
    gateway.fake.error(529, "overloaded_error", "Overloaded", {"retry-after": "0"})

    gateway.ask()

    assert len(gateway.sent) == 2
    assert len(gateway.recorded()) == 1


def test_no_answer_or_log_holds_a_key(start, caplog):
    caplog.set_level(logging.DEBUG)
    gateway = start()
    gateway.fake.error(400, "invalid_request_error", f"bad key {AI_KEY}")
    gateway.fake.error(401, "authentication_error", f"invalid {AI_KEY}")

    echoed = gateway.post(ASK)
    rejected = gateway.post(ASK)

    assert echoed.json()["error"]["message"] == "bad key [AI key]"
    assert rejected.status_code == 502
    assert rejected.headers["x-should-retry"] == "false"
    everything = caplog.text + echoed.text + rejected.text
    assert AI_KEY not in everything
    # The SDK's own debug log is the caller's side.
    ours = [r.getMessage() for r in caplog.records if r.name.startswith("gateway")]
    assert not any(key in line for line in ours for key in KEYS.values())


def test_an_answer_that_cannot_be_costed_is_not_tried_again(start):
    gateway = start()
    gateway.fake.answers.append((200, {"type": "message"}, {}))

    response = gateway.post(ASK)

    assert response.status_code == 502
    assert response.headers["x-should-retry"] == "false"


def test_an_unreachable_anthropic_is_an_error_to_try_again(start, free_port):
    gateway = start(anthropic_url=f"http://127.0.0.1:{free_port()}")

    response = gateway.post(ASK)

    assert response.status_code == 502
    assert "x-should-retry" not in response.headers


def test_a_failure_of_the_gateway_itself_is_not_tried_again(start):
    gateway = start()
    with psycopg.connect(gateway.records_url) as connection:
        connection.execute("DROP TABLE ai_calls")

    response = gateway.post(ASK)

    assert response.status_code == 500
    assert response.headers["x-should-retry"] == "false"
    assert gateway.fake.requests == []


@pytest.mark.parametrize(
    ("model", "usage", "geo", "dollars"),
    [
        ("claude-haiku-5-5", calls.Usage(100_000, output_tokens=1000), None, "0.0105"),
        ("claude-haiku-5-5", calls.Usage(100_001, output_tokens=0), None, "0.0500005"),
        (
            "claude-haiku-5-5",
            calls.Usage(1, cache_read_tokens=100_000),
            None,
            "0.0050005",
        ),
        (
            "claude-haiku-5-5",
            calls.Usage(1000, 1000, 1000, 1000, 1000),
            None,
            "0.000935",
        ),
        ("claude-haiku-5-5", calls.Usage(1000, output_tokens=1000), "us", "0.00066"),
        ("claude-haiku-5-5", calls.Usage(1000, output_tokens=1000), "global", "0.0006"),
    ],
)
def test_prices(model, usage, geo, dollars):
    assert calls.cost(model, usage, geo) == Decimal(dollars)


def test_cache_writes_of_unknown_length_cost_the_most():
    usage = calls.Usage.from_answer(
        {"input_tokens": 1, "output_tokens": 1, "cache_creation_input_tokens": 7}
    )

    assert (usage.cache_write_5m_tokens, usage.cache_write_1h_tokens) == (0, 7)


def key_files(directory, **keys):
    environment = {}
    for name, key in keys.items():
        (directory / name).write_text(f"{key}\n")
        environment[f"GATEWAY_KEY_{name}_FILE"] = str(directory / name)
    return environment


def test_each_gateway_key_file_makes_a_caller(tmp_path, monkeypatch):
    environment = {
        **key_files(tmp_path, l="one", qa="two"),
        "DAILY_LIMIT": "0.03",
        "DAILY_LIMIT_qa": "0.5",
    }
    for name, value in environment.items():
        monkeypatch.setenv(name, value)

    assert callers(environment) == {
        "one": Caller("l", Decimal("0.03")),
        "two": Caller("qa", Decimal("0.5")),
    }


@pytest.mark.parametrize(
    ("keys", "limits", "complaint"),
    [
        ({}, {"DAILY_LIMIT": "1"}, "No GATEWAY_KEY"),
        ({"l": "one"}, {}, "DAILY_LIMIT must"),
        ({"l": "one"}, {"DAILY_LIMIT": "-1"}, "DAILY_LIMIT must"),
        ({"l": "one"}, {"DAILY_LIMIT": "NaN"}, "DAILY_LIMIT must"),
        ({"l": "one"}, {"DAILY_LIMIT": "1", "DAILY_LIMIT_W": "1"}, "no Gateway key"),
        ({"l": "one", "W": "one"}, {"DAILY_LIMIT": "1"}, "same Gateway key"),
        ({"l": ""}, {"DAILY_LIMIT": "1"}, "holds one key"),
        ({"Qa": "one"}, {"DAILY_LIMIT": "1"}, "one Character"),
    ],
)
def test_wrong_settings_stop_the_start(tmp_path, monkeypatch, keys, limits, complaint):
    environment = {**key_files(tmp_path, **keys), **limits}
    for name, value in environment.items():
        monkeypatch.setenv(name, value)

    with pytest.raises(SystemExit, match=complaint):
        callers(environment)


def test_it_starts_from_its_environment_and_secret_files(
    tmp_path, free_port, records_url
):
    fake = FakeAnthropic()
    port = free_port()
    (tmp_path / "ai_key").write_text(f"{AI_KEY}\n")
    log = tmp_path / "gateway.log"
    with fake.serve() as upstream, log.open("w") as output:
        environment = {
            **os.environ,
            **key_files(tmp_path, l=KEYS["l"]),
            "AI_KEY_FILE": str(tmp_path / "ai_key"),
            "DATABASE_URL": records_url,
            "DAILY_LIMIT": "1",
            "ANTHROPIC_URL": upstream,
        }
        process = subprocess.Popen(
            [sys.executable, "-m", "gateway", "--port", str(port)],
            env=environment,
            stdout=output,
            stderr=output,
        )
        try:
            client = anthropic.Anthropic(
                base_url=f"http://127.0.0.1:{port}",
                api_key=KEYS["l"],
                default_headers={"Order-Attempt-Id": "attempt-1"},
                max_retries=8,  # it may still be starting
            )
            client.messages.create(**ASK)  # pyright: ignore
        finally:
            process.terminate()
            process.wait()

    assert fake.headers[0]["authorization"] == f"Bearer {AI_KEY}"
    assert "/v1/messages" in log.read_text()
    assert AI_KEY not in log.read_text()
    assert KEYS["l"] not in log.read_text()
