"""Real processes, real Postgres, real HTTP."""

import json
import subprocess
import sys
import tomllib

import pytest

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


def test_hello_world_ships(config, database_url):
    dev.publisher(config, database_url, "order")
    dev.publisher(config, database_url, "work")
    letters = json.loads((config.parent / "site/greeting.json").read_text())["letters"]
    assert "".join(letter["character"] for letter in letters) == "HelloWorld"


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
