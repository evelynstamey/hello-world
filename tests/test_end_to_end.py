"""Real processes, real Postgres, real HTTP, real browser."""

import json
import shutil
import subprocess
import sys
import threading
import tomllib
from functools import partial
from http.server import SimpleHTTPRequestHandler
from http.server import ThreadingHTTPServer

import pytest
from playwright.sync_api import expect
from playwright.sync_api import sync_playwright

import dev


@pytest.fixture(scope="module")
def config(tmp_path_factory, free_port):
    """The real ports.toml, moved to free ports and a temporary site."""
    directory = tmp_path_factory.mktemp("corporation")
    text = (dev.ROOT / "ports.toml").read_text()
    settings = tomllib.loads(text)
    for url in [settings["qa"], *(port["url"] for port in settings["ports"].values())]:
        text = text.replace(url, f"http://127.0.0.1:{free_port()}")
    text = text.replace(settings["publish_to"], str(directory / "site"))
    path = directory / "ports.toml"
    path.write_text(text)
    with dev.silos(path):
        yield path


@pytest.fixture(scope="module")
def site(config, database_url):
    """What the Publisher ships for one Bulk Order."""
    dev.publisher(config, database_url, "order")
    dev.publisher(config, database_url, "work")
    return config.parent / "site"


@pytest.fixture(scope="module")
def page_url(site, tmp_path_factory):
    """The built page, served as static files with the published Greeting."""
    built = tmp_path_factory.mktemp("page")
    page = dev.ROOT / "page"
    vite = [page / "node_modules/.bin/vite", "build", page, "--outDir", built]
    subprocess.run([*vite, "--emptyOutDir", "--logLevel", "warn"], check=True)
    # Vite also copies whatever `mise run up` last published here. Do not test that.
    shutil.rmtree(built / "data", ignore_errors=True)
    shutil.copytree(site, built / "data")
    handler = partial(SimpleHTTPRequestHandler, directory=built)
    with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield f"http://127.0.0.1:{server.server_port}"
        server.shutdown()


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


def test_stand_ins_honor_the_contract(config):
    runs = {
        character: subprocess.Popen(
            [sys.executable, "-m", "pytest", "-q", "contract-tests"]
            + ["--supplier", port["url"], "--character", character],
            cwd=dev.ROOT,
        )
        for character, port in tomllib.loads(config.read_text())["ports"].items()
    }
    assert [character for character, run in runs.items() if run.wait() != 0] == []
