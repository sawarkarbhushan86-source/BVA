"""Refresh the existing application. Collect, validate, build and atomically publish a generation."""

import argparse
import gzip
import os
import re
import statistics
import time
from collections import defaultdict
from datetime import datetime
from pathlib import Path

import httpx
import numpy as np
import pandas as pd
from fundamentals import file_url, flags, parse
from marketdata import (
    BASE,
    CACHE,
    DATA,
    IST,
    LOG,
    SYMS,
    dump,
    nse_file,
    read,
    request,
    universe_frames,
    yahoo,
    yf_frame,
)
from news import dedup, download, score_news

INDEX_NAMES = [
    "Nifty 50",
    "Nifty Bank",
    "India VIX",
    "Nifty 500",
    "Nifty Midcap 100",
    "Nifty Smallcap 100",
    "Nifty IT",
    "Nifty FMCG",
    "Nifty Auto",
    "Nifty Pharma",
    "Nifty Financial Services",
    "Nifty Metal",
    "Nifty Energy",
    "Nifty Realty",
    "Nifty PSU Bank",
    "Nifty Healthcare Index",
    "Nifty Media",
    "Nifty Oil & Gas",
]
CODES = {
    "Nifty 50": "^NSEI",
    "Nifty Bank": "^NSEBANK",
    "India VIX": "^INDIAVIX",
    "Nifty 500": "^CRSLDX",
    "Sensex": "^BSESN",
}
MODEL_DIR = Path(os.getenv("FINBERT_DIR", CACHE / "models"))


def get_history(sym, replace=False):
    path = CACHE / "long" / (sym + ".json")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and not replace:
        return
    try:
        q = yahoo(sym if sym.startswith("^") else sym + ".NS")
        dump(path, q)
    except Exception:
        LOG.warning("History unavailable for %s. Using exchange archive.", sym)
    time.sleep(0.4)


def collect(statements=True):
    for code in CODES.values():
        get_history(code, True)
    dates = yf_frame("^NSEI").index[-835:]
    raw, adv, eligible = universe_frames(dates)
    codes = set(eligible.columns[eligible.any()]) | set(SYMS)
    for sym in sorted(codes):
        if not re.fullmatch(r"[A-Z0-9&_-]+", sym):
            continue
        get_history(sym, True)
    if statements:
        for sym in SYMS:
            path = CACHE / "archives" / (sym + ".html.gz")
            if path.exists() and time.time() - path.stat().st_mtime < 86400:
                continue
            try:
                r = request(file_url(sym), tries=1)
                if b'id="profit-loss"' in r.content:
                    path.write_bytes(gzip.compress(r.content))
            except httpx.HTTPStatusError as ex:
                if ex.response.status_code == 429:
                    break
            except Exception:
                LOG.warning("Report unavailable for %s", sym)
            time.sleep(3)
    for sym in ("^NSEI", "^NSEBANK", "^BSESN", "^INDIAVIX"):
        try:
            dump(CACHE / "long" / (sym + ".intra"), yahoo(sym, "5m", "1d"))
        except Exception:
            LOG.warning("No intraday chart for %s", sym)


def change(points):
    x, y = [b[1] for b in points[-2:]]
    return dict(price=y, pct=round((y / x - 1) * 100, 2), change=round(y - x, 2))


def indices(dates):
    lines = defaultdict(list)
    for t in dates[-253:]:
        try:
            rows = nse_file(t, True)
        except httpx.HTTPError:
            continue
        lookup = {r[0].lower(): r for r in rows}
        for name in INDEX_NAMES:
            r = lookup.get(name.lower())
            if r and r[5] != "-" and r[1] == t.strftime("%d-%m-%Y"):
                lines[name].append([str(t.date()), float(r[5])])
    lines["Sensex"] = [
        [str(t.date()), round(v, 2)]
        for t, v in yf_frame("^BSESN").close.tail(253).items()
    ]
    out = []
    for name in ["Nifty 50", "Sensex", *INDEX_NAMES[1:]]:
        code = CODES.get(name, name)
        line = lines[name]
        if len(line) < 2 or line[-1][0] != str(dates[-1].date()):
            continue
        path = CACHE / "long" / (code + ".intra")
        intraday = []
        if path.exists():
            intra = read(path)
            for t, v in zip(
                intra["timestamp"], intra["indicators"]["quote"][0]["close"]
            ):
                dt = datetime.fromtimestamp(t, IST)
                if v and str(dt.date()) == line[-1][0]:
                    intraday.append([dt.strftime("%H:%M"), round(v, 2)])
        out.append(
            dict(
                symbol=code,
                company=name.upper(),
                history=line,
                intra=intraday,
                **change(line),
            )
        )
    return out


def fetch_bars(dates):
    # The last session's raw exchange file always wins over a cached provider close.
    latest = {r[0]: r for r in nse_file(dates[-1]) if r[1] in ("EQ", "BE", "RR")}
    raw = {}
    bad = []
    for code in SYMS:
        try:
            q = yf_frame(code).loc[lambda x: x.index.isin(dates)].tail(507)
        except FileNotFoundError:
            q = pd.DataFrame()
        if len(q) < 65 or q.index[-1] != dates[-1]:
            bad.append(code)
            continue
        r = latest[code]
        if abs(q.close.iloc[-1] - float(r[8])) > 0.01:
            bad.append(code)
            continue
        raw[code] = [
            [
                str(t.date()),
                round(a, 2),
                round(b, 2),
                round(c, 2),
                round(d, 2),
                int(e),
                round(f, 5),
            ]
            for t, a, b, c, d, e, f in q[
                ["open", "high", "low", "close", "volume", "adj"]
            ].itertuples(name=None)
        ]
    if bad:
        for t in dates[-507:]:
            for r in nse_file(t):
                if r[0] in bad and r[1] in ("EQ", "BE", "RR") and float(r[8]) > 0:
                    raw.setdefault(r[0], []).append(
                        [
                            str(t.date()),
                            float(r[4]),
                            float(r[5]),
                            float(r[6]),
                            float(r[8]),
                            int(r[10]),
                            float(r[8]),
                        ]
                    )
    for code in SYMS:
        r = latest[code]
        if min(float(r[i]) for i in (3, 4, 5, 6, 8)) <= 0:
            raise ValueError("Invalid NSE quote " + code)
        raw[code][-1][1:6] = [
            float(r[4]),
            float(r[5]),
            float(r[6]),
            float(r[8]),
            int(r[10]),
        ]
    return raw, bad, latest


def indicators(bars, market):
    px = pd.Series({a[0]: a[6] for a in bars})
    ret = px.pct_change(fill_method=None).dropna().tail(63)
    bmk = market.reindex(ret.index)
    last = px.iloc[-1]
    delta = px.diff().tail(14)

    def ema(n):
        return px.ewm(span=n, adjust=False).mean()

    rate = lambda n: (
        round(100 * (last / px.iloc[-n - 1] - 1), 2) if len(px) > n else None
    )
    scaled = bars[-1][4] / last
    return dict(
        month=rate(21),
        quarter=rate(63),
        vol=round(ret.std() * 100 * np.sqrt(252), 2),
        beta=round(ret.cov(bmk) / bmk.var(), 3),
        sessions=min(len(px), 252),
        drawdown=round(100 * (px.tail(252) / px.tail(252).cummax() - 1).min(), 2),
        rsi=round(100 * delta.clip(lower=0).sum() / delta.abs().sum(), 2)
        if delta.abs().sum()
        else None,
        sma50=round(px.tail(50).mean() * scaled, 2),
        sma200=round(px.tail(200).mean() * scaled, 2) if len(px) >= 200 else None,
        macd=round((ema(12) - ema(26)).iloc[-1] * scaled, 2),
    )


def build(fetch_news=True):
    dates = yf_frame("^NSEI").index
    day = str(dates[-1].date())
    actions = read(DATA / "actions.json").get(day, {})
    forecasts = read(DATA / "forecasts.json")
    validation = read(DATA / "validation.json")
    if day != validation["asof"]:
        raise RuntimeError("Re-train before updating model date")
    bars, raw, latest = fetch_bars(dates)
    market = yf_frame("^NSEI").close.pct_change(fill_method=None)
    old = read(DATA / "research.json")
    prev = {s["symbol"]: s for s in old["stocks"]}
    financial = {}
    articles = {}
    stocks = []
    supplemental = defaultdict(list)
    if fetch_news:
        for row in download():
            supplemental[row.pop("symbol")].append(row)
    now = datetime.now(IST).isoformat(timespec="minutes")
    for code, info in SYMS.items():
        values = parse(code)
        old_stock = prev.get(code, {})
        old_news = old_stock.get("news", [])
        items = [
            *supplemental[code],
            *(values.get("announcements", []) if values else []),
            *old_news,
        ]
        articles[code] = list(dedup([n for n in items if n["date"] <= now[:16]]))[:25]
        if values:
            financial[code] = {
                k: v for k, v in values.items() if k not in ("metrics", "announcements")
            }
            financial[code]["retrieved"] = datetime.fromtimestamp(
                (CACHE / "archives" / (code + ".html.gz")).stat().st_mtime, IST
            ).isoformat(timespec="minutes")
        m = {
            k: None
            for k in (
                "pe",
                "pb",
                "eps",
                "cap",
                "roe",
                "roce",
                "de",
                "yield",
                "sectorPE",
                "growth",
                "fcf",
                "ebitda",
                "peg",
                "pledge",
                "shares",
            )
        }
        m.update(values["metrics"] if values else old_stock.get("metrics", {}))
        logo = next((BASE / "static" / "logos").glob(code + ".*"), None)
        hist = bars[code]
        r = latest[code]
        price = float(r[8])
        previous = float(r[3])
        adjustment = actions.get(code)
        if adjustment:
            previous /= adjustment["factor"]
        if abs(previous - hist[-2][4]) > max(0.02, previous * 0.02):
            raise ValueError(
                f"{code}: reconcile prior close and corporate actions before publishing"
            )
        stats = indicators(hist, market)
        model = forecasts[code]
        drivers = sorted(model["shap"].items(), key=lambda t: -abs(t[1]))[:5]
        stocks.append(
            dict(
                symbol=code,
                company=old_stock.get(
                    "company", info["Company Name"].removesuffix(" Ltd.")
                ),
                sector=info["Industry"],
                name=info["Company Name"],
                logo=logo.name if logo else None,
                price=price,
                previous=previous,
                adjustment=adjustment,
                change=round(price - previous, 2),
                pct=round((price / previous - 1) * 100, 2),
                model=model["score"],
                metrics=m,
                priceBasis="raw" if code in raw else "adjusted",
                **stats,
                drivers=[dict(name=k, positive=v > 0, shap=v) for k, v in drivers],
                url=values["url"] if values else old_stock.get("url", file_url(code)),
                flags=flags(m, info["Industry"]),
                history=[[x[0], x[4]] for x in hist[-253:]],
            )
        )
    score_news(articles, bars, MODEL_DIR)
    for s in stocks:
        s["news"] = articles[s["symbol"]]
        tones = [r["tone"] for r in s["news"] if r.get("tone") is not None]
        score = sum(tones) / len(tones) if tones else None
        s["tone"] = (
            None if score is None else 1 if score >= 0.2 else -1 if score <= -0.2 else 0
        )
        m = s["metrics"]
        peers = [p["metrics"] for p in stocks if p["sector"] == s["sector"]]
        pes = [p["pe"] for p in peers if (p["pe"] or 0) > 0]
        m["sectorPE"] = round(statistics.median(pes), 2) if pes else None
        # Only current filings and news are overlaid. Never backfill them into past folds.
        fundamentals = []
        for k in ["pe", "roe", "growth"]:
            vals = [a[k] for a in peers if a[k] is not None and (k != "pe" or a[k] > 0)]
            if m[k] is not None and len(vals) > 2 and (k != "pe" or m[k] > 0):
                pct = sum((v < m[k]) + 0.5 * (v == m[k]) for v in vals) / len(vals)
                fundamentals.append(1 - pct if k == "pe" else pct)
        s["quality"] = (
            round(100 * statistics.mean(fundamentals), 2) if fundamentals else None
        )
        s["newsScore"] = round(50 + 50 * score, 2) if score is not None else None
        parts = [(s["model"], 90), (s["quality"], 5), (s["newsScore"], 5)]
        s["score"] = round(
            sum(x * w for x, w in parts if x is not None)
            / sum(w for x, w in parts if x is not None),
            1,
        )
    stocks.sort(key=lambda s: -s["score"])
    for i, s in enumerate(stocks, 1):
        s["rank"] = i
    benchmarks = indices(dates)
    print(
        "Coverage",
        len(stocks),
        len(financial),
        len(benchmarks),
        "as of",
        day,
        "unadjusted",
        raw,
        flush=True,
    )
    if (
        len(stocks) != 500
        or len(benchmarks) < 7
        or len(financial) < old.get("report", {}).get("coverage", 400)
    ):
        raise ValueError("Incomplete data. Aborted.")
    if len(benchmarks) < len(old["indices"]) or benchmarks[0]["company"] != "NIFTY 50":
        raise ValueError("Index data incomplete")
    dump(DATA / "statements.json.gz", financial)
    dump(DATA / "ohlcv.json.gz", bars)
    dump(
        DATA / "research.json",
        dict(
            date=day,
            built=now,
            indices=benchmarks,
            stocks=stocks,
            report={
                "spearman": validation["horizons"]["30"]["models"]["XGBRanker"]["ic"],
                "coverage": len(financial),
                "rows": validation["horizons"]["30"]["trainRows"],
                "groups": 5,
                "validationStart": validation["horizons"]["30"]["folds"][0]["first"],
            },
        ),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cached", action="store_true")
    parser.add_argument("--skip-training", action="store_true")
    parser.add_argument("--offline", action="store_true")
    args = parser.parse_args()
    if args.offline:
        os.environ["BHARAT_OFFLINE"] = "1"
    if not args.cached and not args.offline:
        collect()
    if not args.skip_training:
        from validation import run

        run()
    build(not args.offline)
