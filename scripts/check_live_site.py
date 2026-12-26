"""The quick check of the live site after each deployment (docs/production.md).

It opens the page in Chrome, as a Visitor would, so it also finds a page that cannot read
its data. It changes nothing.
"""

import argparse
import re
import sys
import time
from pathlib import Path

from playwright.sync_api import Browser
from playwright.sync_api import Error
from playwright.sync_api import expect
from playwright.sync_api import sync_playwright

_PAGE = "https://helloworldcorp.pages.dev"


class Failed(Exception):
    pass


def _assets(html: str) -> set[str]:
    """The files that a build of the page loads. Their names change when their contents do."""
    return set(re.findall(r'/assets/[^"]+', html))


def check(browser: Browser, url: str, build: Path | None, may_be_missing: bool) -> str:
    """What a Visitor sees at `url`, in one sentence. Raises if that is not right."""
    page = browser.new_page()  # a new one each time, so nothing is cached
    try:
        response = page.goto(url)
        assert response  # only None for a move within a page
        html = response.text()
        # A new Cloudflare Pages project answers with a page of its own, and reports success.
        if response.status == 404 or (response.ok and 'id="root"' not in html):
            if may_be_missing:
                return f"The page is not deployed yet, so there is nothing to check at {url}."
            raise Failed(f"there is no page at {url} (HTTP {response.status}).")
        if not response.ok:
            raise Failed(f"{url} answered HTTP {response.status}.")
        if build and _assets(html) != _assets((build / "index.html").read_text()):
            raise Failed(f"the page at {url} is not the build that was uploaded.")

        heading = page.locator("h1[aria-label]")
        expect(heading, "no Greeting appeared").to_be_visible()
        greeting = heading.get_attribute("aria-label") or ""
        drawings = heading.locator("img")
        expect(drawings, "Letters are missing").to_have_count(
            len("".join(greeting.split()))
        )
        for drawing in drawings.all():
            expect(drawing).to_have_js_property("complete", True)
            if not drawing.evaluate("image => image.naturalWidth"):
                raise Failed(f"a drawing did not load: {drawing.get_attribute('src')}")
        heading.get_by_role("button").first.click()
        record = page.get_by_role("dialog", name="Provenance Record")
        expect(record, "no Provenance Record opened").to_be_visible()
        return f"The live site shows {greeting} at {url}."
    finally:
        page.close()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--page", default=_PAGE, help="the page's address")
    parser.add_argument(
        "--build", type=Path, help="fail unless the page is this build of it"
    )
    parser.add_argument(
        "--page-may-be-missing",
        action="store_true",
        help="pass if the page has never been deployed",
    )
    parser.add_argument(
        "--wait",
        type=float,
        default=60,
        help="seconds to keep trying, because an upload takes a while to show",
    )
    args = parser.parse_args()

    deadline = time.monotonic() + args.wait
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(channel="chrome")
        while True:
            try:
                print(check(browser, args.page, args.build, args.page_may_be_missing))
                return
            except (AssertionError, Error, Failed) as failure:
                if time.monotonic() >= deadline:
                    sys.exit(f"Live site check failed: {failure}")
            time.sleep(3)


if __name__ == "__main__":
    main()
