"""Expanding-window research. Run after collecting dated NSE files and price history."""

from __future__ import annotations

import numpy as np
import pandas as pd
import xgboost as xgb
from lightgbm import LGBMRegressor
from marketdata import DATA, SYMS, dump, nse_file, universe_frames, yf_frame
from sklearn.ensemble import RandomForestRegressor

HORIZONS = (7, 30, 90)
WINDOW = 835
BROKERAGE = 3
CHARGES = 12
SLIPPAGE = 8


def metrics(returns, benchmark=None):
    a = np.asarray(returns, float)
    if not len(a) or not np.isfinite(a).all():
        raise ValueError("Invalid return series")
    eq = np.cumprod(np.r_[1, 1 + a])
    sd = a.std(ddof=1) if len(a) > 1 else 0
    down = np.sqrt(np.mean(np.minimum(a, 0) ** 2))
    beta = alpha = None
    if benchmark is not None and np.var(benchmark) > 1e-14:
        beta = np.cov(a, benchmark)[0, 1] / np.var(benchmark, ddof=1)
        alpha = (a.mean() - beta * np.mean(benchmark)) * 25200
    values = {
        "CAGR": 100 * (eq[-1] ** (252 / len(a)) - 1),
        "Sharpe": a.mean() / sd * np.sqrt(252) if sd else None,
        "Sortino": a.mean() / down * np.sqrt(252) if down else None,
        "Max drawdown": 100 * (eq / np.maximum.accumulate(eq) - 1).min(),
        "Volatility": 100 * sd * np.sqrt(252),
        "Alpha": alpha,
        "Beta": beta,
        "Return": 100 * (eq[-1] - 1),
    }
    return {
        k: round(float(v), 3) if v is not None and np.isfinite(v) else None
        for k, v in values.items()
    }


def backtest(picks, prices, bench, one_way):
    # Signal known after close t. Fill at close t+1. Weight drift matters for turnover.
    steps = sorted(picks)
    start = prices.index.get_loc(steps[0]) + 1
    assets = sorted(set().union(*picks.values()))
    px = prices[assets]
    changes = px.ffill().pct_change(fill_method=None)
    ended = px.iloc[::-1].notna().cummax().iloc[::-1]
    changes[(~ended) & px.shift().notna()] = -1
    weights = pd.Series(0.0, index=assets)
    daily = []
    turnover = 0.0
    unfilled = 0
    losses = 0
    for i in range(start, len(prices)):
        date = prices.index[i]
        today = changes.loc[date].fillna(0)
        losses += int(((weights > 0) & (today == -1)).sum())
        gain = weights @ today
        weights = weights * (1 + today) / (1 + gain)
        signal = prices.index[i - 1]
        cost = 0.0
        if signal in picks:
            new = weights * 0
            for symbol in picks[signal]:
                if pd.notna(px.at[date, symbol]):
                    new[symbol] = 1 / len(picks[signal])
                else:
                    unfilled += 1
            traded = float((new - weights).abs().sum())
            turnover += traded
            cost = traded * one_way / 10000
            weights = new
        daily.append((1 + gain) * (1 - cost) - 1)
    curve = pd.Series(daily, index=prices.index[start:])
    return curve, dict(turnover=round(turnover, 2), unfilled=unfilled, writeOffs=losses)


def load_panel(dates):
    raw, adv, eligible = universe_frames(dates)
    symbols = sorted(set(eligible.columns[eligible.any()]) | set(SYMS))
    prices = {}
    fallback = []
    mismatch = []
    for symbol in symbols:
        original = raw[symbol]
        try:
            q = yf_frame(symbol).reindex(dates)
        except (FileNotFoundError, KeyError):
            q = None
        if q is None or (q.close.notna() & original.notna()).sum() < 40:
            prices[symbol] = original
            fallback.append(symbol)
        else:
            # Use returns only on sessions confirmed by the exchange. NSE-only histories
            # remain raw and are reported explicitly, never silently dropped at exit.
            matches = q.close.notna() & original.notna()
            if abs(q.close[matches].iloc[-1] / original[matches].iloc[-1] - 1) > 0.025:
                prices[symbol] = original
                mismatch.append(symbol)
            else:
                prices[symbol] = q.adj.where(original.notna())
    prices = pd.DataFrame(prices, index=dates)
    return (
        prices,
        adv.reindex(columns=symbols),
        eligible.reindex(columns=symbols),
        fallback + mismatch,
    )


def make_features(p, adv):
    daily = p.pct_change(fill_method=None)
    out = {f"Return {n}D": p.pct_change(n, fill_method=None) for n in (1, 7, 21, 63)}
    out["Volatility 1M"] = daily.rolling(21).std()
    out["Volatility 3M"] = daily.rolling(63).std()
    out["RSI"] = daily.clip(lower=0).rolling(14).mean() / daily.abs().rolling(
        14
    ).mean().replace(0, np.nan)
    out["Trend"] = p / p.rolling(50).mean() - 1
    out["Distance from high"] = p / p.rolling(63).max() - 1
    out["Turnover trend"] = adv / adv.shift(21) - 1
    # Absolute changes and ratios require no future membership or full-sample scaling.
    return out


def models():
    return {
        "XGBoost": xgb.XGBRegressor(
            n_estimators=55,
            max_depth=3,
            learning_rate=0.045,
            reg_lambda=8,
            subsample=0.85,
            n_jobs=2,
            random_state=41,
        ),
        "LightGBM": LGBMRegressor(
            n_estimators=50,
            num_leaves=9,
            min_child_samples=180,
            learning_rate=0.045,
            reg_lambda=8,
            verbosity=-1,
            random_state=41,
            n_jobs=2,
        ),
        "Random Forest": RandomForestRegressor(
            n_estimators=28,
            max_depth=5,
            min_samples_leaf=90,
            max_features=0.7,
            n_jobs=2,
            random_state=41,
        ),
    }


def ranking():
    return xgb.XGBRanker(
        n_estimators=48,
        max_depth=3,
        learning_rate=0.05,
        subsample=0.8,
        reg_lambda=6,
        objective="rank:ndcg",
        random_state=41,
        n_jobs=2,
    )


def fit_rank(train, columns):
    ranker = ranking()
    y = np.ceil(train.groupby(level=0).target.rank(pct=True) * 5) - 1
    ranker.fit(train[columns], y, group=train.groupby(level=0).size().to_numpy())
    return ranker


def evaluate(pred):
    out = {}
    for key in pred.columns.drop("target"):
        err = pred.target - pred[key]
        if key != "XGBRanker":
            extra = {
                "mae": round(float(err.abs().mean() * 100), 3),
                "rmse": round(float(np.sqrt((err**2).mean()) * 100), 3),
                "hit": round(
                    float(((pred.target > 0) == (pred[key] > 0)).mean() * 100), 1
                )
                if key != "Zero return"
                else None,
            }
        else:
            extra = {"mae": None, "rmse": None, "hit": None}
        groups = pred.groupby(level=0)
        correlations = [
            q.target.rank().corr(q[key].rank())
            for _, q in groups
            if q[key].nunique() > 1
        ]
        out[key] = dict(
            **extra, ic=round(float(np.mean(correlations)), 4) if correlations else None
        )
    return out


def simulate(picks, price, bench):
    results = {}
    series = {}
    for name, orders in picks.items():
        series[name], results[name] = backtest(
            orders, price, bench, BROKERAGE + CHARGES + SLIPPAGE
        )
    dates = series["XGBRanker"].index
    for k, v in bench.items():
        series[k] = v.loc[dates].pct_change(fill_method=None).fillna(0)
        results[k] = {}
    for name, ret in series.items():
        results[name]["metrics"] = metrics(ret, series["Nifty 500"])
        results[name]["metrics50"] = metrics(ret, series["Nifty 50"])
        line = (1 + ret).cumprod() * 100
        dd = 100 * (line / line.cummax().clip(lower=100) - 1)
        results[name]["curve"] = np.round(line, 4).tolist()
        results[name]["drawdown"] = np.round(dd, 4).tolist()
    return dict(
        dates=dates.strftime("%Y-%m-%d").tolist(),
        series=results,
        costs=dict(brokerage=BROKERAGE, charges=CHARGES, slippage=SLIPPAGE),
    )


def run():
    dates = yf_frame("^NSEI").index[-WINDOW:]
    prices, adv, eligible, fallback = load_panel(dates)
    bench = {
        n: yf_frame(k).close.reindex(dates)
        for k, n in [("^NSEI", "Nifty 50"), ("^CRSLDX", "Nifty 500")]
    }
    for key, series in bench.items():
        for t in series.index[series.isna()]:
            rows = nse_file(t, True)
            series.at[t] = float(
                next(r[5] for r in rows if r[0].lower() == key.lower())
            )
    if any(v.isna().any() for v in bench.values()):
        raise ValueError("Missing benchmark data")
    features = make_features(prices, adv)
    cols = list(features)
    samples = dates[70::7]
    feat = pd.DataFrame(
        {
            n: f.loc[samples].where(eligible.loc[samples]).stack()
            for n, f in features.items()
        }
    )
    feat = feat.replace([np.inf, -np.inf], np.nan).dropna().sort_index()
    current = pd.DataFrame(
        {n: f.iloc[-1].reindex(SYMS) for n, f in features.items()}
    ).replace([np.inf, -np.inf], np.nan)
    output = {s: {} for s in current.index}
    result = {
        "asof": str(dates[-1].date()),
        "start": str(dates[0].date()),
        "rawSeries": fallback,
        "securities": feat.index.get_level_values(1).nunique(),
        "horizons": {},
    }
    picks = {"XGBRanker": {}, "Momentum": {}}
    for h in HORIZONS:
        # Only future outcomes use future data. A terminal disappearance is marked
        # down to zero after its last trade. No look-ahead exclusion of exits.
        marked = prices.ffill().where(prices.iloc[::-1].notna().cummax().iloc[::-1], 0)
        future = marked.shift(-h - 1) / marked.shift(-1).replace(0, np.nan) - 1
        frame = feat.join(future.stack().rename("target")).dropna()
        days = frame.index.unique(0)
        held = days[days >= dates[420]]
        preds = []
        windows = []
        for fold in np.array_split(held, 5):
            cutoff = dates[dates.get_loc(fold[0]) - h - 1]
            train = frame.loc[frame.index.get_level_values(0) < cutoff]
            val = frame.loc[frame.index.get_level_values(0).isin(fold)]
            assert dates.get_loc(train.index[-1][0]) + h + 1 < dates.get_loc(fold[0])
            forecast = val[["target"]].copy()
            forecast["Zero return"] = 0.0
            forecast["Training mean"] = train.target.mean()
            forecast["Momentum"] = val["Return 21D"] * (h / 21)
            for key, m in models().items():
                m.fit(train[cols], train.target.clip(-0.65, 1))
                forecast[key] = m.predict(val[cols])
            ranker = fit_rank(train, cols)
            forecast["XGBRanker"] = ranker.predict(val[cols])
            windows.append(
                {
                    "trainEnd": str(train.index[-1][0].date()),
                    "lastLabel": str(
                        dates[dates.get_loc(train.index[-1][0]) + h + 1].date()
                    ),
                    "first": str(fold[0].date()),
                    "last": str(fold[-1].date()),
                    "rows": len(val),
                    "models": evaluate(forecast),
                }
            )
            preds.append(forecast)
        pred = pd.concat(preds)
        if h == 30:
            for d in held[::4]:
                # Rank the whole decision-day cross section before fill availability is known.
                fold = next(
                    w for w in windows if w["first"] <= str(d.date()) <= w["last"]
                )
                train = frame.loc[: pd.Timestamp(fold["trainEnd"])]
                x = feat.loc[d]
                ranks = pd.Series(fit_rank(train, cols).predict(x), index=x.index)
                picks["XGBRanker"][d] = ranks.nlargest(20).index.tolist()
                picks["Momentum"][d] = x["Return 21D"].nlargest(20).index.tolist()
        errors = pred.target - pred["XGBoost"]
        bands = np.quantile(errors, [0.1, 0.9])
        evaluation = evaluate(pred)
        result["horizons"][str(h)] = {
            "models": evaluation,
            "folds": windows,
            "trainRows": len(frame),
            "observations": len(pred),
            "dates": len(held),
            "errorBand": np.round(bands * 100, 3).tolist(),
        }
        print(h, evaluation, flush=True)
        final = models()["XGBoost"].fit(frame[cols], frame.target.clip(-0.65, 1))
        expected = final.predict(current)
        for s, value in zip(current.index, expected):
            if current.loc[s].isna().sum() > 2:
                continue
            output[s][str(h)] = {
                "return": round(float(value) * 100, 2),
                "low": round(float(value + bands[0]) * 100, 2),
                "high": round(float(value + bands[1]) * 100, 2),
            }
        if h == 30:
            final_rank = fit_rank(frame, cols)
            raw = final_rank.predict(current)
            parts = final_rank.get_booster().predict(
                xgb.DMatrix(current), pred_contribs=True
            )
            assert np.allclose(parts.sum(axis=1), raw, atol=1e-5)
            for i, s in enumerate(current.index):
                output[s]["score"] = round(
                    float(pd.Series(raw).rank(pct=True).iloc[i]) * 100, 1
                )
                output[s]["shap"] = {
                    k: round(float(v), 6) for k, v in zip(cols, parts[i, :-1])
                }
                output[s]["intercept"] = float(parts[i, -1])
                output[s]["margin"] = float(raw[i])
                output[s]["missing"] = current.columns[current.loc[s].isna()].tolist()
    result["backtest"] = simulate(picks, prices, bench)
    dump(DATA / "validation.json", result)
    dump(DATA / "forecasts.json", output)


if __name__ == "__main__":
    run()
