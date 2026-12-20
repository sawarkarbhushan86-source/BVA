"""Run after launching a local test server on port 3100."""

import os
import shutil
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

url = os.getenv("TEST_URL", "http://127.0.0.1:3100/")
with sync_playwright() as browser:
    b = browser.chromium.launch(executable_path=shutil.which("chromium"), headless=True)
    for width in (1440, 768, 390):
        page = b.new_page(viewport={"width": width, "height": 940})
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.set_default_timeout(6000)
        get = page.locator

        def check_layout():
            expect(get("#comparisonChart canvas").first).to_be_visible()
            assert page.evaluate("document.body.scrollWidth") <= width

        def choose(index, name):
            get(f'[data-choose="{index}"]').click()
            get("#stockSearch").fill(name)
            get("#stockSearch").press("Enter")
            expect(get("dialog")).not_to_be_visible()

        page.goto(url, wait_until="networkidle")
        get(".marketHeader .compareLink").click()
        check_layout()
        expect(get(".cmpStock")).to_have_count(2)
        get('[data-compare-size="252"]').click()
        expect(get('[data-compare-size="252"]')).to_have_attribute(
            "aria-pressed", "true"
        )
        choose(2, "RELIANCE")
        expect(get(".cmpStock")).to_have_count(3)
        choose(3, "ITC")
        expect(get(".cmpStock")).to_have_count(4)
        check_layout()
        if os.getenv("CAPTURE"):
            page.wait_for_timeout(300)
            page.screenshot(
                path=str(Path(os.environ["CAPTURE"]) / f"compare-{width}.png")
            )
        choose(1, "M&M")
        expect(get(".cmpStock").nth(1)).to_contain_text("M&M")
        get('[data-drop="2"]').click()
        expect(get(".cmpStock")).to_have_count(3)
        page.reload(wait_until="networkidle")
        check_layout()
        expect(get(".cmpStock")).to_have_count(3)
        with page.expect_download() as dl:
            get("#exportComparison").click()
        csv = dl.value.path().read_text(encoding="utf-8-sig")
        assert (
            '"TCS","M&M","ITC"' in csv
            and "cumulative return (%)" in csv
            and "RELIANCE" not in csv
        )
        get(".comparisonTable th a").first.click()
        expect(get(".stockHead")).to_be_visible()
        get(".peerActions .compareLink").click()
        check_layout()
        expect(get(".cmpStock")).to_have_count(2)
        get("#theme").click()
        assert not errors, errors
        print(
            width,
            "passed: compare, range, add, replace, remove, reload, CSV, research, peers and theme",
        )
        page.close()
    b.close()
