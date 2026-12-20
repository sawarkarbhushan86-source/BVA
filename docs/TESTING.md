# Verification report

**BVA 2.1 · 20 December 2026**

The updated suite passed 31 Python tests. The three comparison tests check independently computed adjusted returns, common dates for four symbols including M&M, and rejection of invalid requests. Both browser suites passed at 1440, 768 and 390 pixels. The comparison suite covers changing the range, adding, replacing and removing companies, exact symbol selection, reload, CSV contents, stock navigation and theme changes. Run `python tests/compare_browser.py` against the disposable service described below. [Comparison results](comparison-results.txt) · [Full Python test list](bva-unit-results.txt)

### Base release 2.0

Reference environment was Linux x86-64 with Python 3.12 and Chromium. Tests use an isolated account database. The bundled close is dated 18 December 2026. Network headlines can subsequently change.

| Check | Result | Scope |
|---|---|---|
| Python unit, API and integration suite | 28 passed | Core calculations, data consistency, account isolation, rollback, source export, retrieval, fallback and PDF responses |
| All-company release sweep | 500 passed | Every ticker matched a statement record and its latest closing bar. All 500 reports opened as one-page PDFs with a limitation notice and source links. |
| Playwright browser workflows | Passed at 1440, 768 and 390 px | Dashboard, indicators, responsive navigation, screening, CSV, reports, valuation, models, news, accounts and portfolio. Desktop and phone also tested model-backed comparisons. |
| Snapshot integrity | Passed | 245,404 unique dated bars across 500 stocks, positive OHLC and adjusted closes, high and low constraints, valid volumes, latest price agreement and 19 index histories |
| Model methodology | Passed structural checks | Five folds at each horizon, labels end before testing, future price mutations do not change earlier features, all 500 SHAP sums match rank margins within tolerance |
| Cached training rerun | Matched | Complete offline refit from the populated raw cache reproduced both forecast and evaluation JSON files byte for byte. |
| Source inspection | Passed on the supplied release | NSE session file reconciled with 500 final close prices. All 500 financial statement pages matched the expected NSE symbol. Checked recent exchange status, indices and headline collection. |
| Local inference | Exercised | Four local model files passed digest verification. CPU Qwen selected a cited TCS/Infosys comparison. The Infosys call returned attributed extracts. Generated unsupported figures and invalid document selections fall back to evidence. |
| Deployment smoke test | Passed for core path | Built a non-root Python 3.12 container with the Cloud network CA provided as a temporary build secret. Ran it with PostgreSQL 16. Checked health, registration, authenticated profile and protected portfolio. Compose configuration parsed. |
| Running preview | Passed | Reached the app over its non-loopback interface, loaded the dashboard and candlestick chart, observed 19 index quotes and a closed exchange state, and verified the dataset date. |

## Known-answer checks

- A level ₹100 crore cash flow discounted at 10% forever, with 10 crore shares, values each share at ₹100. ₹300 crore net debt reduces the value to ₹70. A discount rate equal to perpetual growth is rejected.
- Buy ten shares at ₹100 with ₹10 fees and five at ₹120 with ₹5 fees. Sell twelve at ₹150 with ₹12 fees. Verified ₹536 realised profit and three shares remaining at ₹363 total basis.
- Returns of +10%, −25% and +10% produce a −9.25% cumulative return, −25% drawdown, beta 1 and alpha 0 against themselves.
- A signal preceding a 50% price jump earns nothing from the jump under next-close execution. Initial cost and later terminal loss are charged in their respective sessions.

## Run the tests locally

```sh
python -m pip install -r dev.txt
python -m unittest -v
python tests/check_release.py
ruff check *.py tests/*.py --select F,E9
python -m playwright install chromium
```

Start a disposable service in one terminal. Ensure `DATABASE_URL` is empty and choose a fresh filename. The end-to-end script creates three random accounts and trades. Keep it away from a real portfolio database.

```sh
DATABASE_URL="" SQLITE_PATH=.state/browser-test.sqlite3 REFRESH_INTERVAL=0 python -m uvicorn main:app --host 127.0.0.1 --port 3100
```

In a second activated terminal run `python tests/e2e.py`. The default target is loopback port 3100. Set `TEST_URL` to override it and `TEST_CAPTURE` to save a failure screenshot. The browser test expects the included release content. It checks layout overflow, JavaScript errors, failed requests, persistence, downloaded files and visible navigation results.

For the included build, SHA-256 digests after independent retraining were

```text
22ee7754cdd3061531b3160819fb3ff4867466cca92e37f497e0cbe3875d3a46  data/validation.json
a8e9ee8b0e7aa6b6afc452cbb627a82e5f3d61bc17fcb5d0fc45ba0d1c5c342e  data/forecasts.json
```

[Browser log](browser-results.txt) · [Release sweep](release-results.txt) · [Unit tests](unit-results.txt)

## Boundaries

These checks do not establish predictive skill or independently audit every financial cell, publisher link, model sentence, browser, operating system or permutation of controls. Actual Upstox delivery during an open session and Gemini responses were not exercised because credentials were unavailable. The system was observed while the exchange was closed. Local inference latency varies. Colab, production load, high availability, backup restoration, full Compose orchestration, commercial licensing and external security testing remain unverified.

## Download verification

The archive was extracted in a separate directory with the example configuration. All 28 tests, the 500-company PDF sweep, the Python error checks and all local documentation links passed there. The packaged dataset contains 3,127 distinct stories when runtime feeds are disabled. Counts in the online service vary as new items arrive. The tests reused the installed Python environment.
