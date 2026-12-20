# BVA · Bharat Value AI

**Indian equity research with reproducible model tests, source-linked analysis and portfolio accounting.** Explore 500 Nifty 500 constituents and 19 indices, check a company's numbers against filings, and inspect the evidence behind each score.

[Setup and deployment](docs/DEPLOYMENT.md) · [Evaluation](docs/EVALUATION.md) · [Test report](docs/TESTING.md) · [Upgrade audit](docs/AUDIT.md) · [Database](docs/SCHEMA.md)

![Bharat Value AI dashboard with a Reliance candlestick chart, market indices, movers and stock rankings](docs/dashboard.png)

## Start locally

Use Python 3.12 from the extracted project directory. No credentials, database service, training job or JavaScript build are needed for the first run.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
python -m uvicorn main:app --host 127.0.0.1 --port 3000
```

On Windows PowerShell, activate with `.\.venv\Scripts\Activate.ps1` and copy the config with `Copy-Item .env.example .env`. Visit [the dashboard](http://127.0.0.1:3000/), [API reference](http://127.0.0.1:3000/docs) or [health check](http://127.0.0.1:3000/health).

The bundled generation covers the **18 December 2026 market close**. It was assembled on 19 December and includes later announcements. With network access the worker checks market status and requests updated quotes and headlines. To use only the bundled data, set `REFRESH_INTERVAL=0` and `LLM_PROVIDER=extractive`. Interactive API documentation and external links need a network connection.

The compact download includes the research data, computed FinBERT scores, model results and all application code. It excludes private accounts, raw caches and about 1.2 GB of optional model weights. Without local weights or a Gemini key the assistant returns retrieved evidence and calculations, labelled **Extractive**. Follow [the inference instructions](docs/DEPLOYMENT.md#local-inference) for generative answers and new FinBERT scores.

## Compare Indian equities

Choose **Compare** on the dashboard to start with TCS and Infosys. On a company page, **Compare** starts with that stock and a sector peer. Select any ticker card to replace it, or select **Add stock** to see up to four companies. The URL keeps your selected symbols and period.

![BVA comparison view showing adjusted returns and company metrics for TCS, Infosys, Reliance and ITC](docs/comparison.png)

The chart rebases each series to 0% on the first common trading date. The four periods request 21, 63, 126 or 252 trading intervals. If the shared history is shorter, the page displays the actual dates and count. Raw-price fallbacks are identified. Latest quotes are kept separate from the dated comparison. The CSV includes metric names, sources, dates and cumulative returns.

[Open a local comparison](http://127.0.0.1:3000/#compare/TCS,INFY,RELIANCE,ITC/252) after starting the app.

## A five-minute research workflow

1. Open **All indices**, select a benchmark and change the period. On the main chart, change the stock and switch between price, candles, SMA, Bollinger Bands, volume, RSI and MACD. Check the price timestamp separately from the research date.
2. Open **Screener**, start with **Quality**, combine sector and numeric filters, and sort by ROE. Save the screen and export matching rows to CSV. Star a stock to add it to the watchlist.
3. Search for **Reliance Industries**. Inspect annual and quarterly results, risk, peer multiples, financial flags, forecast ranges and TreeSHAP contributions. Edit the DCF growth, discount rate and net debt, then compare the three scenarios. Download the PDF to preserve a dated brief.
4. Ask **Compare TCS and Infosys** or **What did Infosys say about AI in its earnings call?** Follow the citations to check each answer. The Infosys FY26 report and Q2 FY27 call have full-text search. Other document links may be available without indexed text.
5. Open **Models**. Switch between 7, 30 and 90 trading sessions, compare test folds and inspect drawdowns relative to both indices. Open **News** to filter linked headlines and see five-session returns where enough history exists.
6. Create a local account to enter buy and sell transactions. **Portfolio** shows open cost, realised and unrealised P&L, sector weights, correlations, minimum-variance weights, stress losses and cash-flow-matched benchmark comparisons. This is a manual ledger with no order execution.

## Data coverage in the included release

| Measure | Observed coverage |
|---|---:|
| Stocks with positive NSE closes and dated daily bars | 500 |
| OHLCV rows | 245,404 |
| Companies with ten annual periods | 414 |
| Companies with quarterly statements / ownership tables | 498 / 497 |
| Explicit promoter pledge disclosures parsed | 13 |
| Companies with market capitalisation | 470 |
| Distinct linked items after aggregation / five-session impacts | 3,127 / 2,028 |
| Indexed PDF passages | 2,115 |
| Companies with all three return estimates | 498 |

Unavailable fields stay blank. Missing pledge data cannot establish zero pledging. The largest source of linked items is exchange announcements. Quotes, chart bars, financials, model runs and publication dates have different update schedules.

## Model result worth discussing

Across five expanding test folds the **30-session XGBRanker mean rank correlation was −0.0102**. The return regressor's MAE was 9.409 percentage points against 9.260 for zero return. The equal-weight top-20 strategy achieved 10.281% annualised after assumed costs during the test period, with a 16.685% maximum drawdown. The short period, universe proxy and inconsistent dividend treatment limit the comparison. These results provide weak evidence for stock selection.

[Read the evaluation](docs/EVALUATION.md) for every model, benchmark, date boundary, cost and limitation. The displayed score also uses current fundamentals and news. Only the historical technical model was backtested.

## Architecture

![Scheduled worker, separate research build, evidence index, FastAPI, private database and browser](docs/ARCHITECTURE.svg)

| Responsibility | Entry points |
|---|---|
| HTTP API, health, validation, request logging, static assets | `main.py`, `static/` |
| Exchange archives, quote checks and background jobs | `marketdata.py`, `feeds.py`, `refresh.py` |
| Company statements, red flags and DCF | `fundamentals.py` |
| Common-session comparisons and cumulative returns | `comparison.py`, `static/compare.js` |
| Walk-forward tests, model fitting, SHAP and trading simulation | `validation.py` |
| News ingestion, deduplication, events and FinBERT | `news.py`, `sentiment.py` |
| Retrieval, model adapters, document import | `research.py`, `assistant.py`, `documents.py`, `setup_models.py` |
| Sessions, saved filters, private ledger and statistics | `accounts.py`, `schema.sql`, `portfolio.py` |
| PDF generation | `reports.py` |

### Example API calls

```sh
curl -fsS http://127.0.0.1:3000/api/quotes
curl -fsS 'http://127.0.0.1:3000/api/stocks?q=INFY'
curl -fsS 'http://127.0.0.1:3000/api/compare?symbols=TCS,INFY,ITC&sessions=63'
curl -fsS http://127.0.0.1:3000/api/validation
curl -fsS http://127.0.0.1:3000/api/ask -H 'Content-Type: application/json' -d '{"question":"Compare TCS and Infosys"}'
curl -fsS http://127.0.0.1:3000/api/reports/INFY -o INFY.pdf
```

### Verification

```sh
python -m pip install -r dev.txt
python -m unittest -v
python tests/check_release.py
```

See [testing instructions](docs/TESTING.md) for browser tests and limitations. [Deployment](docs/DEPLOYMENT.md) covers Docker, PostgreSQL, credentials, Colab and rebuilding data.

## Sources, permissions and intended use

[NSE historical archives](https://www.nseindia.com/all-reports), [Nifty 500 members](https://nsearchives.nseindia.com/content/indices/ind_nifty500list.csv), [Yahoo Finance](https://finance.yahoo.com/), [Screener](https://www.screener.in/), NSE and BSE filings, [Economic Times RSS](https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms), previously linked Groww headlines, and [Infosys investor materials](https://www.infosys.com/investors/) supply data. Links and attribution are retained in the application. The adapters depend on third-party availability, terms, licences and quotas. Check permitted use before collecting, sharing, publishing or commercialising data, document text, headlines, logos or model weights. Public accessibility alone does not grant redistribution rights. Replace sources with licensed equivalents where required.

The frontend bundles Apache ECharts 6.0.0, ZRender, Lucide icons and Inter. Licence notices are under `static/`. The chart entry file is in `docs/chart-entry.js`. Optional inference uses [Qwen](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF) and [FinBERT](https://huggingface.co/Xenova/finbert). Check their model cards and applicable terms.

This is an educational research application. Values may be delayed, revised or missing. Forecasts are experimental and generated text may be wrong. Verify against primary disclosures. No regulated advice, order execution or return guarantee is provided.
