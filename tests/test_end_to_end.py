"""Real processes, real Postgres, real HTTP, real browser."""

import json
import os
import shutil
import subprocess
import sys
import threading
import tomllib
from contextlib import contextmanager
from functools import partial
from http.server import SimpleHTTPRequestHandler
from http.server import ThreadingHTTPServer

import pytest
from playwright.sync_api import expect
from playwright.sync_api import sync_playwright

import harness


@pytest.fixture(scope="module")
def config(tmp_path_factory, free_port):
    """The real ports.toml, moved to free ports and a temporary site."""
    directory = tmp_path_factory.mktemp("corporation")
    text = (harness.ROOT / "ports.toml").read_text()
    settings = tomllib.loads(text)
    for url in [settings["qa"], *(port["url"] for port in settings["ports"].values())]:
        text = text.replace(url, f"http://127.0.0.1:{free_port()}")
    text = text.replace(settings["publish_to"], str(directory / "site"))
    path = directory / "ports.toml"
    path.write_text(text)
    with harness.servers(path):
        yield path


@pytest.fixture(scope="module")
def site(config, database_url):
    """What the Publisher ships for one Bulk Order."""
    harness.publisher(config, database_url, "order")
    harness.publisher(config, database_url, "work")
    return config.parent / "site"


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
        expect(record).to_contain_text("Supplierstand-in")
        record.get_by_role("button", name="Close").click()
        expect(record).to_be_hidden()
        browser.close()


def test_suppliers_honor_the_contract(config):
    runs = {
        character: subprocess.Popen(
            [sys.executable, "-m", "pytest", "-q", "contract-tests"]
            + ["--supplier", port["url"], "--character", character],
            cwd=harness.ROOT,
        )
        for character, port in tomllib.loads(config.read_text())["ports"].items()
    }
    assert [character for character, run in runs.items() if run.wait() != 0] == []
