"""Deploys with a fake Wrangler, which keeps what it was given. No test reaches Cloudflare."""

import json
import sys

import pytest

from publisher.site import CloudflarePages

WRANGLER = """#!{python}
import json, os, pathlib, sys
log = pathlib.Path({log!r})
site = pathlib.Path(sys.argv[-1])
files = {{str(p.relative_to(site)): p.read_text() for p in site.rglob("*") if p.is_file()}}
with log.open("a") as lines:
    print(json.dumps(dict(arguments=sys.argv[1:-1], env=dict(os.environ), files=files)), file=lines)
if files["data/greeting.json"] == "refused":
    sys.exit("Authentication error")
"""


class Cloudflare:
    def __init__(self, directory):
        self.log = directory / "log"
        self.wrangler = directory / "wrangler"
        self.wrangler.write_text(
            WRANGLER.format(python=sys.executable, log=str(self.log))
        )
        self.wrangler.chmod(0o755)
        self.page = directory / "page"
        self.page.mkdir()
        (self.page / "index.html").write_text("the page")
        self.memory = directory / "deployed"

    def home(self):
        return CloudflarePages(
            self.page, self.memory, "greeting", "account", "token", str(self.wrangler)
        )

    def deployments(self):
        return [json.loads(line) for line in self.log.read_text().splitlines()]


@pytest.fixture
def cloudflare(tmp_path):
    return Cloudflare(tmp_path)


def test_a_deployment_is_the_page_with_only_the_current_files(cloudflare, monkeypatch):
    monkeypatch.setenv("DATABASE_PASSWORD_FILE", "private")
    home = cloudflare.home()
    home.update({"1.svg": "old", "greeting.json": "1"})
    home.update({"2.svg": "new", "greeting.json": "2"})

    last = cloudflare.deployments()[-1]
    assert last["files"] == {
        "index.html": "the page",
        "data/2.svg": "new",
        "data/greeting.json": "2",
    }
    assert last["arguments"][:4] == ["pages", "deploy", "--project-name", "greeting"]
    assert last["env"]["CLOUDFLARE_API_TOKEN"] == "token"
    assert "DATABASE_PASSWORD_FILE" not in last["env"]


def test_a_new_process_deploys_only_when_something_changed(cloudflare):
    files = {"greeting.json": "1"}
    cloudflare.home().update(files)
    cloudflare.home().update(files)
    assert len(cloudflare.deployments()) == 1

    (cloudflare.page / "index.html").write_text("a new page")
    cloudflare.home().update(files)
    assert len(cloudflare.deployments()) == 2


def test_a_refused_deployment_is_an_error_and_is_tried_again(cloudflare):
    for _ in range(2):
        with pytest.raises(RuntimeError, match="Authentication error"):
            cloudflare.home().update({"greeting.json": "refused"})
    assert len(cloudflare.deployments()) == 2
