"""Shared data adapters. Files under the raw cache are never served."""

from __future__ import annotations

import csv
import gzip
import json
import logging
import os
import time
from datetime import timedelta, timezone
from pathlib import Path
from urllib.parse import quote

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent / ".env")
import httpx
import numpy as np
import pandas as pd

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"
CACHE = Path(os.getenv("BHARAT_CACHE", BASE / ".cache")).resolve()
IST = timezone(timedelta(hours=5, minutes=30))
SYMS = {r["Symbol"]: r for r in csv.DictReader((DATA / "nifty500.csv").open())}
NSE = "https://nsearchives.nseindia.com"
LOG = logging.getLogger("bharat")
HEADERS = {"User-Agent": "BharatValueResearch/2.0"}


def dump(path, obj):
    temp = path.with_suffix(".part")
    content = json.dumps(
        obj, allow_nan=False, ensure_ascii=False, separators=(",", ":")
    ).encode()
    temp.write_bytes(
        gzip.compress(content, compresslevel=5) if path.suffix == ".gz" else content
    )
    temp.replace(path)


def read(path):
    return json.loads(
        gzip.decompress(path.read_bytes())
        if path.suffix == ".gz"
        else path.read_bytes()
    )


def request(url, *, tries=3, timeout=18, **kw):
    for attempt in range(tries):
        try:
            response = httpx.get(url, timeout=timeout, follow_redirects=True, **kw)
            response.raise_for_status()
            return response
        except httpx.HTTPError as err:
            status = (
                err.response.status_code
                if isinstance(err, httpx.HTTPStatusError)
                else 0
            )
            if 400 <= status < 500 and status not in (408, 429):
                raise
            if attempt + 1 == tries:
                raise
            pause = 2**attempt
            if status == 429:
                delay = err.response.headers.get("Retry-After", "60")
                if not delay.isdigit() or int(delay) > 20:
                    raise
                pause = max(pause, int(delay))
            time.sleep(pause)


def yahoo(code, interval="1d", period="5y"):
    for host in ("query1", "query2"):
        try:
            url = f"https://{host}.finance.yahoo.com/v8/finance/chart/{quote(code)}?interval={interval}&range={period}"
            payload = request(url, headers=HEADERS, tries=2).json()["chart"]["result"][
                0
            ]
            if payload["meta"]["symbol"].upper() != code.upper():
                raise ValueError("Wrong instrument")
            return payload
        except Exception:
            if host == "query2":
                raise


def yf_frame(s):
    data = read(CACHE / "long" / f"{s}.json")
    indexes = (
        pd.to_datetime(data["timestamp"], unit="s", utc=True)
        .tz_convert(IST)
        .tz_localize(None)
        .normalize()
    )
    indicators = data["indicators"]
    q = pd.DataFrame(indicators["quote"][0], index=indexes)
    q["adj"] = indicators["adjclose"][0]["adjclose"]
    q = q.loc[~q.index.duplicated(keep="last")].sort_index()
    valid = (q[["open", "high", "low", "close", "adj"]] > 0).all(axis=1) & (
        q.volume >= 0
    )
    valid &= (q.high >= q[["open", "low", "close"]].max(axis=1) - 0.015) & (
        q.low <= q[["open", "high", "close"]].min(axis=1) + 0.015
    )
    return q.loc[valid]


def nse_file(date, indices=False):
    stem = date.strftime("%d%m%Y")
    name = ("i" if indices else "") + stem + ".gz"
    path = CACHE / "archives" / name
    if not path.exists():
        if os.getenv("BHARAT_OFFLINE") == "1":
            raise FileNotFoundError(f"Offline cache lacks {name}")
        endpoint = (
            "/content/indices/ind_close_all_"
            if indices
            else "/products/content/sec_bhavdata_full_"
        )
        result = request(NSE + endpoint + stem + ".csv", headers=HEADERS).content
        if not result.startswith(b"Index Name" if indices else b"SYMBOL"):
            raise ValueError("Invalid exchange response")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(gzip.compress(result))
        time.sleep(0.4)
    with gzip.open(path, "rt", encoding="utf-8-sig", errors="replace") as handle:
        return list(csv.reader(handle, skipinitialspace=True))[1:]


def universe_frames(dates):
    cache = CACHE / "panel"
    # Never deserialize cached external objects. Only tabular gzip-encoded CSV is used.
    cache = cache.with_name(f"panel-{dates[0].date()}-{dates[-1].date()}.csv.gz")
    if not cache.exists():
        with gzip.open(cache.with_suffix(".part"), "wt", compresslevel=1) as f:
            out = csv.writer(f)
            for date in dates:
                rows = nse_file(date)
                if (
                    len(rows) < 500
                    or rows[0][2].lower() != date.strftime("%d-%b-%Y").lower()
                ):
                    raise ValueError(f"Missing or mismatched session {date}")
                for r in rows:
                    if (
                        len(r) > 11
                        and r[1] in ("EQ", "BE", "RR")
                        and r[8] != "-"
                        and r[11] != "-"
                    ):
                        out.writerow([str(date.date()), r[0], r[8], r[11], r[1]])
        cache.with_suffix(".part").replace(cache)
    flat = pd.read_csv(
        cache,
        names=["day", "symbol", "close", "turn", "series"],
        parse_dates=["day"],
        keep_default_na=False,
    )
    flat = flat.sort_values("turn").drop_duplicates(["day", "symbol"], keep="last")
    panel = flat.pivot(
        index="day", columns="symbol", values=["close", "turn", "series"]
    )
    turn = panel["turn"].astype(float).where(panel["series"] == "EQ")
    turn.loc[
        :, turn.columns.str.contains(r"ETF|BEES|NIFTY|LIQUID|GOLDSHARE|SILVER|SENSEX")
    ] = np.nan
    adv = turn.rolling(21, min_periods=19).mean()
    return (
        panel["close"].astype(float),
        adv,
        adv.rank(axis=1, ascending=False, method="first") <= 300,
    )
