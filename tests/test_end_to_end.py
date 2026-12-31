"""Real processes, real Postgres, real HTTP, real browser.

A Supplier that uses AI has a `tests/fake_ai.py` in its folder, which holds:

- `answer(request) -> str | None`: what the fake Anthropic says to `request`, the body of a
  Messages API call, or None if another Supplier made it.
- `AI_CALLS_PER_LETTER`: how many AI calls one Letter takes with those answers.
"""

import base64
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import threading
import tomllib
from contextlib import contextmanager
from decimal import Decimal
from functools import partial
from http.server import BaseHTTPRequestHandler
from http.server import SimpleHTTPRequestHandler
from http.server import ThreadingHTTPServer

import anthropic
import hat
import psycopg
import pytest
import stand_in
import summarizer
from playwright.sync_api import expect
from playwright.sync_api import sync_playwright

import harness
from publisher.clients import HttpGateway
from qa.rendering import render


@pytest.fixture(scope="module")
def keys(tmp_path_factory):
    """The Gateway key file of each caller."""
    return harness.gateway_keys(tmp_path_factory.mktemp("secrets"))


class FakeWikipedia(BaseHTTPRequestHandler):
    """Serves a page in the shape of Wikipedia's, so that no test reaches the real one."""

    def do_GET(self):
        page = {"extract": "L is the twelfth letter of the Latin alphabet."}
        answer_json(self, {"query": {"pages": [page]}})


def answer_json(handler, body):
    content = json.dumps(body).encode()
    handler.send_response(200)
    handler.send_header("content-type", "application/json")
    handler.send_header("content-length", str(len(content)))
    handler.end_headers()
    handler.wfile.write(content)


@contextmanager
def serving(handler):
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}"
        server.shutdown()


@pytest.fixture(scope="module")
def config(tmp_path_factory, free_port, keys):
    """The real suppliers.toml, moved to free ports and a temporary site."""
    directory = tmp_path_factory.mktemp("corporation")
    text = (harness.ROOT / "suppliers.toml").read_text()
    settings = tomllib.loads(text)
    services = [settings["qa"], settings["gateway"]]
    for url in [*services, *(seat["url"] for seat in settings["seats"].values())]:
        text = text.replace(url, f"http://127.0.0.1:{free_port()}")
    text = text.replace(settings["publish_to"], str(directory / "site"))
    path = directory / "suppliers.toml"
    path.write_text(text)
    with serving(FakeWikipedia) as wikipedia_url:
        with harness.servers(path, keys, wikipedia_url):
            yield path


# The real suppliers.toml.
SETTINGS = tomllib.loads((harness.ROOT / "suppliers.toml").read_text())
REAL_SEATS = [c for c, s in SETTINGS["seats"].items() if s["supplier"] != "stand-in"]


def load(path):
    name = f"fake_ai_of_{path.parents[1].name}"
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# By the Supplier's name, as in suppliers.toml.
FAKE_AIS = {
    path.parents[1].name: load(path)
    for path in sorted(harness.ROOT.glob("suppliers/*/tests/fake_ai.py"))
}


def drawings():
    """Each drawing that a Supplier can make in these tests, and the Character ordered."""
    for character, seat in SETTINGS["seats"].items():
        match seat["supplier"]:
            case "stand-in":
                yield stand_in.draw(character), character
            case "hat":
                # QA's judgment is not tested here, so every draw passes.
                for letter in hat.HAT:
                    yield hat.picture(letter), character
            case "summarizer":
                for cover in summarizer.COVERS:
                    yield summarizer.draw(character, cover), character


# What the fake Anthropic reads in each picture that QA sends it.
READINGS = {
    base64.b64encode(render(drawing)).decode(): character
    for drawing, character in drawings()
}


def fake_answer(request) -> str:
    """What the fake Anthropic says to `request`."""
    content = request["messages"][-1]["content"]
    if isinstance(content, list):  # QA's picture
        return READINGS[content[0]["source"]["data"]]
    answers = [fake.answer(request) for fake in FAKE_AIS.values()]
    answers = [answer for answer in answers if answer is not None]
    assert len(answers) <= 1, f"More than one Supplier claims {request}"
    return answers[0] if answers else "L"  # for the test that makes its own AI call


class FakeAnthropic(BaseHTTPRequestHandler):
    """Answers every AI call without a model, so that no test spends money."""

    def do_POST(self):
        request = json.loads(self.rfile.read(int(self.headers["content-length"])))
        usage = {"input_tokens": 1000, "output_tokens": 100}
        content = [{"type": "text", "text": fake_answer(request)}]
        answer = {"type": "message", "content": content, "usage": usage}
        answer_json(self, {**answer, "stop_reason": "end_turn"})


@pytest.fixture(scope="module")
def gateway(config, database_url, keys):
    """The AI Gateway, sending its AI calls to the fake Anthropic."""
    url = tomllib.loads(config.read_text())["gateway"]
    with serving(FakeAnthropic) as anthropic_url:
        with harness.gateway(url, database_url, keys, anthropic_url):
            yield url


@pytest.fixture(scope="module")
def site(config, database_url, gateway, keys):
    """What the Publisher ships for one Bulk Order."""
    harness.publisher(config, database_url, keys["publisher"], "order")
    harness.publisher(config, database_url, keys["publisher"], "work")
    return config.parent / "site"


def test_the_publisher_saves_what_each_order_attempt_cost(site, database_url):
    with psycopg.connect(database_url) as connection:
        rows = connection.execute(
            "SELECT ai_calls, cost_usd FROM order_attempt_costs ORDER BY ai_calls"
        ).fetchall()
    calls = []
    for character in SETTINGS["greeting"].replace(" ", ""):
        fake = FAKE_AIS.get(SETTINGS["seats"][character]["supplier"])
        calls.append(fake.AI_CALLS_PER_LETTER if fake else 0)
    # Every fake AI call uses the same tokens, so costs the same.
    assert rows == [(n, n * Decimal("0.00015")) for n in sorted(calls)]


@pytest.mark.parametrize("seat", REAL_SEATS)
def test_the_publisher_reads_the_cost_of_ai_calls_from_the_gateway(gateway, keys, seat):
    attempt = f"one-attempt-{seat}"
    client = anthropic.Anthropic(base_url=gateway, api_key=keys[seat].read_text())
    answer = client.messages.create(
        model="claude-haiku-5-5",
        max_tokens=100,
        messages=[{"role": "user", "content": "Which letter?"}],
        extra_headers={"Order-Attempt-Id": attempt},
    )
    assert [block.text for block in answer.content if block.type == "text"] == ["L"]
    cost = HttpGateway(gateway, keys["publisher"].read_text())(attempt)
    assert (cost.ai_calls, cost.input_tokens, cost.output_tokens) == (1, 1000, 100)
    assert cost.cost_usd == Decimal("0.00015")


class OpenToOtherSites(SimpleHTTPRequestHandler):
    """Like Cloudflare with the `_headers` that the Publisher uploads."""

    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()


@contextmanager
def static_site(directory, handler=SimpleHTTPRequestHandler):
    serve = partial(handler, directory=directory)
    with ThreadingHTTPServer(("127.0.0.1", 0), serve) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}"
        server.shutdown()


def build_page(directory, **env):
    page = harness.ROOT / "page"
    vite = [page / "node_modules/.bin/vite", "build", page, "--outDir", directory]
    subprocess.run(
        [*vite, "--emptyOutDir", "--logLevel", "warn"],
        check=True,
        env={**os.environ, **env},
    )


@pytest.fixture(scope="module", params=["production", "local"])
def page_url(request, site, tmp_path_factory):
    """The built page. In production the data is another site. Locally it is beside the page."""
    built = tmp_path_factory.mktemp("page")
    if request.param == "production":
        with static_site(site, OpenToOtherSites) as data_url:
            build_page(built, VITE_DATA_URL=data_url)
            with static_site(built) as url:
                yield url
    else:
        build_page(built)
        shutil.copytree(site, built / "data")
        with static_site(built) as url:
            yield url


def test_hello_world_ships(site):
    letters = json.loads((site / "greeting.json").read_text())["letters"]
    assert "".join(letter["character"] for letter in letters) == "HelloWorld"


def test_a_visitor_opens_a_provenance_record(page_url):
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        page = browser.new_page()
        page.goto(page_url)
        expect(page.get_by_role("heading", name="Hello World")).to_be_visible()
        drawings = page.locator("h1 img")
        expect(drawings).to_have_count(10)
        for drawing in drawings.all():
            expect(drawing).to_have_js_property("complete", True)
            assert drawing.evaluate("image => image.naturalWidth") > 0

        page.get_by_role("button", name="How the W was made").click()
        record = page.get_by_role("dialog", name="Provenance Record")
        expect(record).to_contain_text("Provenance Record: W")
        expect(record).to_contain_text("Supplierhat")
        record.get_by_role("button", name="Close").click()
        expect(record).to_be_hidden()
        browser.close()


@pytest.fixture(scope="module")
def built_for_production(tmp_path_factory, site):
    """The page as deploy-page builds it, and the data it reads, each at its own address."""
    data = tmp_path_factory.mktemp("data")
    shutil.copytree(site, data, dirs_exist_ok=True)
    built = tmp_path_factory.mktemp("built")
    with static_site(data, OpenToOtherSites) as data_url:
        build_page(built, VITE_DATA_URL=data_url)
        yield built, data


def check_live_site(url, *options):
    script = harness.ROOT / "scripts/check_live_site.py"
    return subprocess.run(
        [sys.executable, script, "--page", url, "--wait", "0", *options],
        capture_output=True,
        text=True,
    )


def test_the_live_site_check_passes_a_working_site(built_for_production):
    built, _ = built_for_production
    with static_site(built) as url:
        result = check_live_site(url, "--build", built)
    assert result.returncode == 0, result.stderr
    assert "shows Hello World" in result.stdout


@pytest.mark.parametrize("missing", ["*.svg", "greeting.json"])
def test_the_live_site_check_fails_without_its_data(built_for_production, missing):
    built, data = built_for_production
    hidden = {path: path.read_bytes() for path in data.glob(missing)}
    for path in hidden:
        path.unlink()
    try:
        with static_site(built) as url:
            result = check_live_site(url, "--page-may-be-missing")
    finally:
        for path, content in hidden.items():
            path.write_bytes(content)
    assert result.returncode == 1
    assert "Live site check failed" in result.stderr


# What a new Cloudflare Pages project answered with before anything was uploaded to it.
PLACEHOLDER = "<!DOCTYPE html><title>Hello World</title><body><p>Hello World</p></body>"


@pytest.mark.parametrize("placeholder", [PLACEHOLDER, None], ids=["placeholder", "404"])
def test_a_page_not_deployed_yet_passes_only_if_allowed(tmp_path, placeholder):
    if placeholder:
        (tmp_path / "index.html").write_text(placeholder)
    with static_site(tmp_path) as url:
        page = url if placeholder else f"{url}/nowhere"
        strict = check_live_site(page)
        allowed = check_live_site(page, "--page-may-be-missing")
    assert strict.returncode == 1
    assert "no page" in strict.stderr
    assert allowed.returncode == 0, allowed.stderr
    assert "not deployed yet" in allowed.stdout


def test_the_live_site_check_fails_on_an_older_page(built_for_production, tmp_path):
    built, _ = built_for_production
    (tmp_path / "index.html").write_text(
        '<script type="module" src="/assets/index-newer.js"></script>'
    )
    with static_site(built) as url:
        result = check_live_site(url, "--build", tmp_path)
    assert result.returncode == 1
    assert "not the build that was uploaded" in result.stderr


def test_suppliers_honor_the_contract(config, gateway):
    runs = {
        character: subprocess.Popen(
            [sys.executable, "-m", "pytest", "-q", "contract-tests"]
            + ["--supplier", seat["url"], "--character", character],
            cwd=harness.ROOT,
        )
        for character, seat in tomllib.loads(config.read_text())["seats"].items()
    }
    assert [character for character, run in runs.items() if run.wait() != 0] == []
