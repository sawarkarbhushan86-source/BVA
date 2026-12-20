# Upgrade audit and remaining risks

## Scope

The original project comprised a FastAPI service, static browser application, Nifty 100 research files, a price and news preparation script, XGBoost ranker, lexicon sentiment classifier, local retrieval code and regression tests. There was no account database, portfolio ledger or container deployment. This revision extends those files and separates data collection, analytics, accounts and reporting into modules. The original company search, watchlist, index views, filters, CSV export, methodology, cited comparisons, API and project download remain available.

| Area | Original finding | Change and remaining constraint |
|---|---|---|
| Prices | Fixed 100-stock release, hardcoded counts and status, close-only charts | 500 symbols, 19 indices, NSE reconciliation, delayed and broker adapters, timestamped cache, OHLCV and indicator charts. Full intraday coverage requires a permitted broker feed. |
| Reliability | Upstream interruptions could invalidate a refresh. Corporate actions can create spurious moves | Provider isolation, timeouts, retry limits, date checks, source validation and retained dated closes. CHOICEIN's 1:1 bonus on 18 December 2026 required dividing ₹773.25 by two for a valid comparison. Other actions need ongoing review. |
| Prediction | One ranking approach on a current list offered limited comparative evidence | Three regressors, one ranker, three baselines and five chronological folds per horizon. A dated liquidity universe helps with selection bias. Exact historical membership and fully versioned events are unavailable. |
| Trading simulation | No cost-aware benchmark analysis | Next-close fills, turnover and slippage, two index comparisons and interactive curves. Short evaluation window, imperfect dividend matching and no market-depth simulation. |
| Statements | Point-in-time ratios without enough historical context | Annual and quarterly tables, balance sheets, ownership, peer medians, warnings and DCF. Market caps missing for 30 names. Only 13 explicit pledge values. Never interpret an absent figure as zero. |
| Research | Template answers and headline retrieval lacked generative inference and PDF evidence | Local Qwen, optional Gemini, cited evidence and follow-ups. Full-text coverage currently consists of two Infosys documents. Retrieval can miss synonyms, confuse a company alias or select a weak passage. Source publication dates are incomplete. |
| Sentiment | Keyword scoring missed context and had no event measure | Quantised FinBERT, linked filings, deduplication, rule-based event categories and observed returns. Finance language and Indian disclosures may differ from training data. Exact normalisation misses paraphrases. Missing scores remain unclassified. |
| Screening | A narrow set of predicates and browser-local stars | Range combinations, presets, sorting, saved screens, search and export. Account preferences and guest storage are independent. |
| Portfolio | No private transaction history or risk view | Account-scoped FIFO, cash-flow comparators, stress, sector, correlations and long-only optimisation. Dividends, stock splits, taxes and symbol changes require reconciliation. No execution or broker synchronisation. |
| Interface | Limited chart interaction and fixed desktop assumptions | Responsive terminal, light and dark themes, market breadth, sector tiles, searchable company chart, rankings, news and models. Tested on Chromium at three widths. |
| Reports | No downloadable stock research document | Dated PDF reports for all stocks. They reflect the stored research generation. Intraday quotes and private DCF inputs are separate. |
| Operations | No database, sessions, worker, deployment definition or browser suite | SQLite or PostgreSQL, authenticated cookies, jobs, logging, Docker, tests and runbook. High availability, security assessment and licensing review remain deployment work. |

## Calculation notes

- Valuation uses provider P/E and reported book value for P/B. Positive P/Es form a sector median. PEG divides P/E by positive three-year EPS CAGR expressed in percentage points. Debt/equity divides borrowings by positive equity capital plus reserves. EBITDA uses reported operating profit as an approximation and may be unsuitable for financial firms. The latest annual free cash flow and estimated share count from market cap divided by reference price are starting inputs. Verify them against filings.
- DCF discounts five annual cash flows. Terminal value at year five equals the fifth cash flow multiplied by one plus perpetual growth, divided by discount rate less perpetual growth. Subtract net debt where appropriate, then divide by shares. Crore rupees divided by crore shares yields rupees per share. Bear and bull cases shift annual growth by four percentage points. These are scenarios chosen for sensitivity analysis.
- Portfolio trades use rupees at entry and paise in storage. FIFO buys include allocated fees. Sale fees reduce realised gains. The risk calculation uses up to 126 common adjusted-return sessions with at least 25 observations for at most 60 positions. Correlation and minimum variance are historical estimates. The minimum-variance optimiser allows weights between zero and one with a unit sum. No trading costs or allocation caps are applied to the optimum.
- Benchmark P&L purchases or sells fractional index units against the same net external trade flows using closing marks. Comparisons require both index histories to cover all trade dates. Risk statistics and curves stop at the research date. Current marks may have newer timestamps. This is distinct from a time-weighted total-return calculation.
- Event impact compares the first closing mark strictly after the item's calendar date to the close five sessions later. It makes no causal or abnormal-return claim. Where multiple symbols share an article, the displayed article impact refers to the originating record.
- FinBERT confidence describes the predicted text class. The stock rank is a percentile-based score. Neither represents the probability of a profitable purchase.

## Release decision

Suitable for a private research demonstration with clear evidence and limitations. Before using real client data or deploying to the public, verify feed and redistribution rights, test entitled open-market behaviour, add operational monitoring and security controls, and validate an untouched future period. See [deployment](DEPLOYMENT.md) and [evaluation](EVALUATION.md).
