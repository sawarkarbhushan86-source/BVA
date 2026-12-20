# Model evaluation · 18 December 2026

## What the results support

**The 30-session ranking model had almost no cross-sectional predictive power.** Its mean out-of-sample Spearman correlation was −0.0102. XGBoost's 30-session return error was 9.409 percentage points in MAE, compared with 9.260 for simply predicting zero. A favourable realised return for one basket does not validate individual forecasts. Use the scores for research triage and inspect the filings before drawing conclusions.

The [machine-readable results](../data/validation.json) contain every evaluation fold, equity curve, drawdown and both sets of benchmark-relative statistics. The [forecast file](../data/forecasts.json) contains the model margins and individual contributions. These files came from [validation.py](../validation.py).

## Data and decision rule

- The panel spans **2023-07-31 through 2026-12-18** over 835 exchange sessions. It uses the Nifty 50 trading calendar and dated NSE equity turnover files. At each signal date, candidates rank in the top 300 by trailing 21-session average traded value with at least 19 observations. The filter uses EQ turnover and excludes common ETF and index name patterns. After feature checks, 894 different symbols contributed observations.
- This historical liquidity screen reduces dependence on today's constituents. It does **not** reconstruct historical Nifty 500 membership. Symbols are imperfect identifiers following mergers or renames. Later price revisions, incomplete histories, the ETF filter and corporate actions can bias the sample. The current 500-symbol list is used for the app and final scoring.
- Adjusted closes are restricted to NSE-observed dates. 46 series in the assembled panel used raw exchange closes because a sufficiently matched provider series was unavailable. All names are listed under `rawSeries`. Historical adjustments may change. Benchmarks are price indices, so their dividend treatment differs.
- Signals use only information through the close of day *t*. Features are 1, 7, 21 and 63-session returns, volatility over 21 and 63 sessions, a 14-session ratio of positive to absolute returns, deviation from a 50-session mean, distance from a 63-session high and the change in trailing turnover. Scoring dates are seven sessions apart after a 70-session warmup.
- The target for horizon *h* is the return from close *t+1* to close *t+1+h*. Unavailable or zero entry marks are excluded from the supervised label set. Temporary gaps use carried marks. A permanent disappearance receives a zero terminal mark, a conservative assumption which uses knowledge of the end of the available series. Real suspension and settlement outcomes may be different.
- Five contiguous expanding-window tests begin after 420 sessions. No training label reaches the first decision of its test fold. Regression training targets are clipped to [−65%, +100%] while reported errors use original returns. A fixed random seed, shallow trees, shrinkage and minimum leaf sizes limit complexity. No parameter search used these results. Observations overlap, so raw sample counts overstate independent evidence.
- The ranker uses five relevance buckets per date and XGBoost's NDCG objective. Regressions use XGBoost, LightGBM and Random Forest. Baselines predict zero, the training mean, or a scaled trailing 21-session return. MAE and RMSE are percentage points. Hit rate compares positive versus nonpositive returns. IC averages within-date Spearman correlations. A dash means the statistic is undefined or inappropriate.

## Out-of-sample comparisons

### 7 trading sessions

17,277 test observations across 59 signal dates. The final fit used 31,923 labelled rows. Pooled 10th and 90th percentile XGBoost residuals were -6.976 and +7.298 percentage points.

| Model | MAE | RMSE | Hit rate % | Mean IC |
|---|---:|---:|---:|---:|
| Zero return | 4.514 | 6.461 | — | — |
| Training mean | 4.529 | 6.457 | 49.8 | — |
| Momentum | 5.617 | 7.904 | 48.2 | -0.0117 |
| XGBoost | 4.544 | 6.468 | 50.0 | 0.0043 |
| LightGBM | 4.549 | 6.474 | 49.7 | -0.0051 |
| Random Forest | 4.55 | 6.475 | 50.0 | 0.0033 |
| XGBRanker | — | — | — | 0.0191 |

| Fold | Last train signal | Last label | First test signal | Last test signal | Rows | Ranker IC |
|---:|---|---|---|---|---:|---:|
| 1 | 2025-03-24 | 2025-04-04 | 2025-04-16 | 2025-08-05 | 3,548 | -0.0293 |
| 2 | 2025-07-25 | 2025-08-06 | 2025-08-14 | 2025-12-08 | 3,497 | 0.0115 |
| 3 | 2025-11-27 | 2025-12-09 | 2025-12-17 | 2026-04-15 | 3,507 | 0.0502 |
| 4 | 2026-04-02 | 2026-04-16 | 2026-04-24 | 2026-08-14 | 3,557 | 0.0445 |
| 5 | 2026-08-05 | 2026-08-17 | 2026-08-25 | 2026-12-08 | 3,168 | 0.0188 |

### 30 trading sessions

16,121 test observations across 55 signal dates. The final fit used 30,767 labelled rows. Pooled 10th and 90th percentile XGBoost residuals were -13.850 and +14.777 percentage points.

| Model | MAE | RMSE | Hit rate % | Mean IC |
|---|---:|---:|---:|---:|
| Zero return | 9.26 | 13.224 | — | — |
| Training mean | 9.35 | 13.196 | 51.0 | — |
| Momentum | 16.386 | 22.935 | 48.6 | -0.002 |
| XGBoost | 9.409 | 13.266 | 49.5 | 0.0268 |
| LightGBM | 9.408 | 13.265 | 49.7 | 0.0273 |
| Random Forest | 9.422 | 13.285 | 49.2 | 0.0231 |
| XGBRanker | — | — | — | -0.0102 |

| Fold | Last train signal | Last label | First test signal | Last test signal | Rows | Ranker IC |
|---:|---|---|---|---|---:|---:|
| 1 | 2025-02-19 | 2025-04-08 | 2025-04-16 | 2025-07-25 | 3,257 | -0.0552 |
| 2 | 2025-06-17 | 2025-07-30 | 2025-08-05 | 2025-11-18 | 3,208 | -0.0423 |
| 3 | 2025-10-07 | 2025-11-21 | 2025-11-27 | 2026-03-11 | 3,192 | 0.0155 |
| 4 | 2026-01-29 | 2026-03-16 | 2026-03-20 | 2026-07-07 | 3,274 | 0.0077 |
| 5 | 2026-05-26 | 2026-07-10 | 2026-07-16 | 2026-10-27 | 3,190 | 0.0234 |

### 90 trading sessions

13,815 test observations across 47 signal dates. The final fit used 28,461 labelled rows. Pooled 10th and 90th percentile XGBoost residuals were -23.907 and +25.113 percentage points.

| Model | MAE | RMSE | Hit rate % | Mean IC |
|---|---:|---:|---:|---:|
| Zero return | 16.209 | 24.38 | — | — |
| Training mean | 16.487 | 24.226 | 50.1 | — |
| Momentum | 43.09 | 61.553 | 48.2 | -0.0182 |
| XGBoost | 16.637 | 24.414 | 50.3 | 0.0218 |
| LightGBM | 16.647 | 24.408 | 50.6 | 0.0363 |
| Random Forest | 16.693 | 24.436 | 50.0 | 0.0243 |
| XGBRanker | — | — | — | 0.0489 |

| Fold | Last train signal | Last label | First test signal | Last test signal | Rows | Ranker IC |
|---:|---|---|---|---|---:|---:|
| 1 | 2024-11-22 | 2025-04-03 | 2025-04-16 | 2025-07-16 | 2,962 | 0.062 |
| 2 | 2025-03-03 | 2025-07-16 | 2025-07-25 | 2025-10-28 | 2,925 | 0.1215 |
| 3 | 2025-06-17 | 2025-10-28 | 2025-11-07 | 2026-01-29 | 2,590 | 0.0642 |
| 4 | 2025-09-16 | 2026-01-29 | 2026-02-09 | 2026-05-06 | 2,670 | -0.088 |
| 5 | 2025-12-17 | 2026-05-06 | 2026-05-15 | 2026-08-05 | 2,668 | 0.075 |

## Strategy results after costs

The simulation covers **2025-04-17 to 2026-12-18**, with 414 daily marks. The 30-session ranker selects the top 20 names at equal weight every fourth signal, or 28 sessions. The momentum comparator buys the top 20 trailing 21-session returns. Decisions precede the fill by one close. The simulation ranks the full eligible feature set before checking fill availability. Missing fills remain in cash. Holdings drift between rebalances. End-of-period positions stay marked to market.

Each rupee of traded notional incurs 3 bps of brokerage, 12 bps of charges and 8 bps of slippage. The 23 bps one-way cost also applies to the initial purchase. These are assumptions. Real expenses vary by instrument, broker, date, tax treatment and order size. There is no leverage, financing, capacity constraint, individual tax model or simulated order book.

| Series | Return % | CAGR % | Vol % | Max DD % | Sharpe | Sortino | Alpha % | Beta |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| XGBRanker | 17.441 | 10.281 | 20.469 | -16.685 | 0.58 | 0.828 | 3.137 | 1.182 |
| Momentum | 14.699 | 8.706 | 24.183 | -29.24 | 0.467 | 0.621 | 2.857 | 1.142 |
| Nifty 50 | 7.869 | 4.719 | 13.13 | -15.56 | 0.417 | 0.617 | -1.452 | 0.936 |
| Nifty 500 | 11.256 | 6.708 | 13.434 | -14.818 | 0.55 | 0.794 | 0.0 | 1.0 |

| Series | Alpha vs Nifty 50 % | Beta vs Nifty 50 | Cumulative turnover × | Missed fills | Terminal write-offs |
|---|---:|---:|---:|---:|---:|
| XGBRanker | 6.454 | 0.992 | 25.02 | 0 | 0 |
| Momentum | 6.36 | 0.903 | 24.9 | 0 | 0 |
| Nifty 50 | 0.0 | 1.0 | — | — | — |
| Nifty 500 | 2.032 | 0.98 | — | — | — |

The first table uses Nifty 500 as the reference. Statistics use 252 sessions per year and a zero risk-free rate. CAGR compounds the net daily series. Sharpe divides annualised mean by annualised sample standard deviation. Sortino uses the root mean square of negative daily deviations with zero on other days. Drawdown is the percentage below the previous peak, including starting capital. Beta divides sample covariance by benchmark variance. Alpha is 252 times the mean daily return less beta times mean daily benchmark return. The benchmark starts at the first fill close, with no initial transaction cost.

## What the application shows

The live research table sorts a separate, experimental combination of the 30-session model percentile (90%), sector-relative positive P/E, ROE and growth (5% together) and mean FinBERT tone mapped to 0–100 (5%). Missing components are dropped and weights rescaled. **The simulation tests the technical ranker alone.** Present-day statements and articles do not have a complete, historically timestamped revision history and never enter earlier folds. The published 18 December price cross-section was assembled on 19 December and can include later disclosures.

TreeSHAP values in a stock profile sum with the baseline to the raw model margin. They do not directly explain the final blended percentile or establish causation. XGBoost uses learned missing-value directions. Seven names have at least one missing feature. HEGAM and ICICILIFE have more than two missing features, so the return models withhold all three estimates for these two securities.

The forecast interval shifts the point estimate by historical pooled residual quantiles. Coverage is uncalibrated for an individual stock. Confidence is labelled low because test errors are material and mean rank correlations are small. No model probability of profit is estimated.

## Before relying on a result

Acquire a licensed point-in-time constituent, identifier, delisting and corporate-action history. Compare consistent total-return benchmarks, simulate realistic fills, freeze a future holdout and estimate uncertainty with date-block resampling. Store original filing release times, revisions and publication lags before backtesting a combined strategy. The present sample covers fewer than two years of strategy returns and cannot establish persistence.
