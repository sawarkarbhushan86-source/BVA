"""Run against a disposable database. Generates unique local accounts."""

import os
import secrets
import shutil

from playwright.sync_api import expect, sync_playwright

BASE = os.getenv("TEST_URL", "http://127.0.0.1:3100/")
with sync_playwright() as browser:
    b = browser.chromium.launch(executable_path=shutil.which("chromium"), headless=True)
    for w in (1440, 768, 390):
        page = b.new_page(viewport={"width": w, "height": 905})
        page.set_default_timeout(5200)
        get = page.locator
        click = lambda q: get(q).first.click()
        fill = lambda q, s: get(q).fill(s)
        select = lambda q, s: get(q).select_option(s)
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on(
            "response",
            lambda r: (
                errors.append(str(r.status) + " " + r.url) if r.status >= 400 else None
            ),
        )

        def verify_layout():
            width = page.evaluate("document.body.scrollWidth")
            assert width <= w, (w, width, page.url)

        try:
            page.goto(BASE, wait_until="networkidle")
            expect(get("#candles canvas")).to_be_visible()
            verify_layout()
            click("#theme")
            click(".allIndices")
            click('dialog [data-index="6"]')
            click('[data-period="3M"]')
            page.keyboard.press("Escape")
            click('[data-more="losers"]')
            expect(get(".moverList .neg")).to_have_count(6)
            click('[data-more="gainers"]')
            for v in ["rsi", "macd", "volume"]:
                select("#lower", v)
            select("#overlay", "bands")
            click('[data-bars="22"]')
            click('[data-more="candles"]')
            click('[data-more="switchstock"]')
            fill("#stockSearch", "Infosys")
            click(".searchResult")
            expect(get("#terminalChart")).to_contain_text("Infosys")
            get(".rankPanel .star").first.click()
            click('nav [href="#watchlist"]')
            expect(get("tbody tr")).to_have_count(1)
            page.reload(wait_until="networkidle")
            expect(get("tbody tr")).to_have_count(1)
            click(".rankPanel .star")
            click(".empty a")
            expect(get("tbody tr")).to_have_count(15)
            verify_layout()
            click('[data-p="2"]')
            expect(get("td").first).to_have_text("16")
            click('[data-preset="Quality"]')
            click("#filters .primary")
            select("#sortBy", "roe")
            click('[data-more="saveScreen"]')
            fill("#saveFilter input", "Quality test")
            click("#saveFilter .primary")
            click('[data-more="clearScreen"]')
            select("#savedScreens", "Quality test")
            with page.expect_download() as dl:
                click('[data-action="export"]')
            assert len(dl.value.path().read_text().splitlines()) > 2
            print(
                w, "charts, layout, movers, watchlist, screener and CSV OK", flush=True
            )
            click("#search")
            fill("#stockSearch", "Reliance Industries")
            get("#stockSearch").press("Enter")
            expect(get(".stockHead")).to_contain_text("Reliance")
            verify_layout()
            for val in ["quarterly", "balance", "ownership", "annual"]:
                select("#statementType", val)
                assert get("#statementTable tbody tr").count() > 0
            with page.expect_download() as dl:
                click(".stockNav a")
            assert dl.value.path().read_bytes().startswith(b"%PDF")
            click('[data-more="dcf"]')
            fill('input[name="net_debt"]', "0")
            click("#dcf .primary")
            expect(get("#cases tbody tr")).to_have_count(3)
            page.keyboard.press("Escape")
            click('nav [href="#models"]')
            expect(get("#validationChart canvas")).to_be_visible()
            select("#curveType", "drawdown")
            select("#betaBench", "metrics50")
            select("#horizon", "90")
            click("#comparison summary")
            expect(get("#comparison details tbody tr")).to_have_count(5)
            verify_layout()
            click('nav [href="#news"]')
            select("#newsTone", "1")
            fill("#newsSearch", "Reliance")
            assert get(".newsitem").count() > 0
            verify_layout()
            print(
                w,
                "filings, PDF, scenarios, benchmarks, model folds and news OK",
                flush=True,
            )
            click('nav [href="#portfolio"]')
            click('[data-more="signup"]')
            username = "test_" + secrets.token_hex(5)
            pwd = secrets.token_hex(13)
            fill('[name="username"]', username)
            fill('[name="password"]', pwd)
            click("#login .primary")
            for sym in ["RELIANCE", "TCS"]:
                click('[data-more="trade"]')
                fill('[name="ticker"]', sym)
                fill('[name="quantity"]', "10")
                fill(
                    '[name="trade_date"]',
                    page.request.get(BASE + "api/overview").json()["indices"][0][
                        "history"
                    ][-10][0],
                )
                fill('[name="price"]', "1000")
                click("#trade .primary")
                expect(get("#modal")).not_to_be_visible()
            expect(get(".corr")).to_have_count(4)
            expect(get("#portfolioChart canvas")).to_be_visible()
            get("#shock").fill("-33")
            expect(get("#shockPct")).to_have_text("-33%")
            verify_layout()
            click('nav [href="#dashboard"]')
            click(".rankPanel .star")
            click("#person")
            click('[data-more="logout"]')
            expect(get("#person.signed")).to_have_count(0)
            click("#person")
            fill('[name="username"]', username)
            fill('[name="password"]', pwd)
            click("#login .primary")
            expect(get("#person.signed")).to_have_count(1)
            click('nav [href="#watchlist"]')
            expect(get("tbody tr")).to_have_count(1)
            print(
                w,
                "authentication, ledger, heatmap, stress and user watchlist OK",
                flush=True,
            )
            if w != 768:
                click("#askNav")
                fill("dialog .askForm input", "Compare TCS and Infosys")
                get("dialog .askForm input").press("Enter")
                expect(get(".answer").first).to_contain_text("TCS", timeout=55000)
                assert get(".refs a").count() >= 2
                print(
                    w,
                    "research engine",
                    get(".researchLabel").first.inner_text(),
                    flush=True,
                )
                page.keyboard.press("Escape")
            assert not errors, errors
        except Exception:
            print(
                "Failure",
                page.url,
                errors,
                get("dialog").inner_text()[:200] if get("dialog").is_visible() else "",
                flush=True,
            )
            if os.getenv("TEST_CAPTURE"):
                page.screenshot(path=os.environ["TEST_CAPTURE"])
            raise
        page.close()
