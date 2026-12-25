"""Publishes the Greeting as data files for the page. Hides their layout, home and replacement."""

import json
import os
import shutil
import subprocess
from collections.abc import Mapping
from collections.abc import Sequence
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Protocol

from publisher.orders import Letter
from publisher.orders import positions

_UPLOAD_LIMIT = 300  # seconds


class Home(Protocol):
    def update(self, files: Mapping[str, str]) -> None:
        """Make these the data files, so that a Visitor never gets half of one."""
        ...


class Folder:
    """Beside a page that something else serves, as when running locally."""

    def __init__(self, directory: Path):
        self._directory = directory

    def update(self, files: Mapping[str, str]) -> None:
        self._directory.mkdir(parents=True, exist_ok=True)
        for name, text in files.items():
            path = self._directory / name
            if path.exists() and path.read_text() == text:
                continue
            draft = path.with_suffix(".draft")
            draft.write_text(text)
            os.replace(draft, path)


class CloudflarePages:
    """Uploads the built page and the data files together, because a deployment is a whole site.

    Deployments are limited each month, so it remembers the last one in `memory` and never
    repeats it, even in a new process.
    """

    def __init__(
        self,
        page: Path,
        memory: Path,
        project: str,
        account_id: str,
        api_token: str,
        wrangler: str = "wrangler",
    ):
        self._page = page
        self._memory = memory
        self._command = [wrangler, "pages", "deploy", "--project-name", project]
        self._command += ["--branch", "main", "--commit-dirty=true"]
        self._env = {
            "CLOUDFLARE_ACCOUNT_ID": account_id,
            "CLOUDFLARE_API_TOKEN": api_token,
            "WRANGLER_SEND_METRICS": "false",
            "CI": "true",  # never ask a question
        }

    def update(self, files: Mapping[str, str]) -> None:
        with TemporaryDirectory() as directory:
            site = Path(directory, "site")
            shutil.copytree(self._page, site)
            (site / "data").mkdir()
            for name, text in files.items():
                (site / "data" / name).write_text(text)
            fingerprint = _fingerprint(site)
            if self._memory.exists() and self._memory.read_text() == fingerprint:
                return
            self._deploy(site, directory)
        self._memory.write_text(fingerprint)

    def _deploy(self, site: Path, home: str) -> None:
        result = subprocess.run(
            [*self._command, str(site)],
            cwd=home,
            env={"PATH": os.environ["PATH"], "HOME": home, **self._env},
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            timeout=_UPLOAD_LIMIT,
        )
        if result.returncode != 0:
            raise RuntimeError(f"Cloudflare Pages: {result.stdout[-2000:]}")


def _fingerprint(directory: Path) -> str:
    files = sorted(path for path in directory.rglob("*") if path.is_file())
    hashes = [
        (str(path.relative_to(directory)), sha256(path.read_bytes()).hexdigest())
        for path in files
    ]
    return sha256(json.dumps(hashes).encode()).hexdigest()


class Site:
    def __init__(self, home: Home, greeting: str):
        self._home = home
        self._greeting = greeting
        self._published: dict[str, str] | None = None

    def publish(self, letters: Sequence[Letter]) -> None:
        """Safe to repeat: does nothing if this process has already published these Letters.

        Does nothing until every Position has a Current Letter.
        """
        if len(letters) < len(positions(self._greeting)):
            return
        # Drawings go first, under names that never change, so the index never points at nothing.
        files = {
            f"{letter.order_id}.svg": letter.delivery.drawing for letter in letters
        }
        index = {
            "greeting": self._greeting,
            "letters": [_entry(letter) for letter in letters],
        }
        files["greeting.json"] = json.dumps(index, indent=2)
        if files != self._published:
            self._home.update(files)
            self._published = files


def _entry(letter: Letter) -> dict[str, object]:
    outcomes = [attempt["outcome"] for attempt in letter.attempts]
    return {
        "position": letter.position,
        "character": letter.delivery.character,
        "drawing": f"{letter.order_id}.svg",
        # Facts only. Evidence and rejection reasons can be AI-written, so they stay private.
        "provenance": {
            "order": letter.order_id,
            "supplier": letter.attempts[-1]["supplier"],
            "orderAttempts": len(outcomes),
            "qaRejections": outcomes.count("rejected"),
            "supplierRounds": letter.delivery.supplier_rounds,
            "seconds": round(letter.delivery.seconds, 3),
        },
    }
