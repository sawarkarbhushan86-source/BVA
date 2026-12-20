"""Non-blocking refresh coordinator. The validated historical generation stays immutable."""

from __future__ import annotations

import logging
import math
import os
import time
from datetime import datetime, timedelta
from threading import Lock

from marketdata import BASE, IST, SYMS, dump, nse_file, read, request, yahoo
from news import dedup, download, score_news
from refresh import MODEL_DIR

log = logging.getLogger("bharat")


class Feeds:
    def __init__(self, snapshot, bars):
        self.snapshot = snapshot
        self.bars = bars
        self.state = BASE / ".state"
        self.state.mkdir(exist_ok=True, parents=True)
        self.history = {}
        self.tick = {}
        self.idx = {}
        self.status = "Unknown"
        self.checked = None
        self.news = []
        self.last_news = 0
        self.last_index = 0
        self.subscribed = {}
        self.lock = Lock()
        self.cache = self.state / "market-cache.json"
        if self.cache.exists() and os.getenv("REFRESH_INTERVAL", "300") != "0":
            try:
                old = read(self.cache)
                if old["base"] == snapshot["date"]:
                    self.tick = old["stock"]
                    self.idx = old["index"]
                    self.news = old["news"]
                    self.history = old.get("history", {})
            except Exception:
                log.warning("Discarded invalid quote cache")

    def subscribe(self, code):
        self.subscribed[code] = time.time()

    def accept(self, book, code, now, price, previous, stamp, source, candle=None):
        if (
            stamp > now + timedelta(minutes=2)
            or stamp.date().isoformat() < self.snapshot["date"]
        ):
            return
        if (
            not price
            or not previous
            or min(price, previous) <= 0
            or not all(math.isfinite(x) for x in [price, previous])
        ):
            return
        t = stamp.isoformat(timespec="seconds")
        if t < book.get(code, {}).get("time", ""):
            return
        payload = dict(
            time=t,
            price=round(price, 2),
            change=round(price - previous, 2),
            pct=round(100 * (price / previous - 1), 2),
            source=source,
        )
        if candle:
            payload["bar"] = candle
        book[code] = payload

    def status_check(self, now):
        item = request(
            "https://www.nseindia.com/api/marketStatus", tries=2, timeout=7
        ).json()["marketState"]
        cm = next(x for x in item if x["market"] == "Capital Market")
        when = datetime.strptime(cm["tradeDate"][:11], "%d-%b-%Y").date()
        if cm["marketStatus"].lower() == "open" and when == now.date():
            self.status = "Open"
        elif cm["marketStatus"].lower() in ("close", "closed"):
            self.status = "Closed"
        else:
            self.status = "Pre-open" if when == now.date() else "Unknown"
        self.checked = now.isoformat(timespec="seconds")
        return when

    def close_data(self, now, day):
        if day.isoformat() <= self.snapshot["date"]:
            return
        if self.tick and sum(
            x["time"][:10] == day.isoformat() and x["source"] == "NSE close"
            for x in self.tick.values()
        ) >= len(SYMS):
            return
        rows = nse_file(day)
        stamp = datetime.combine(day, datetime.strptime("15:30", "%H:%M").time(), IST)
        for row in rows:
            if (
                row[0] not in SYMS
                or row[1] not in ("EQ", "RR", "BE")
                or row[2].lower() != day.strftime("%d-%b-%Y").lower()
            ):
                continue
            candle = [str(day), *[float(row[i]) for i in [4, 5, 6, 8]], int(row[10])]
            if (
                min(candle[1:5]) <= 0
                or candle[2] < max(candle[1], candle[4])
                or candle[3] > min(candle[1], candle[4])
            ):
                continue
            self.history.setdefault(row[0], {})[str(day)] = candle
            if abs(float(row[8]) / float(row[3]) - 1) > 0.35:
                continue
            self.accept(
                self.tick,
                row[0],
                now,
                float(row[8]),
                float(row[3]),
                stamp,
                "NSE close",
                candle,
            )

    def index_data(self, now):
        data = request(
            "https://www.nseindia.com/api/allIndices", timeout=8, tries=2
        ).json()
        stamp = datetime.strptime(data["timestamp"][:17], "%d-%b-%Y %H:%M").replace(
            tzinfo=IST
        )
        for item in data["data"]:
            code = item["index"].upper()
            if code not in [s["company"] for s in self.snapshot["indices"]]:
                continue
            self.accept(
                self.idx,
                code,
                now,
                item["last"],
                item["previousClose"],
                stamp,
                "NSE indices",
            )
        q = yahoo("^BSESN", "1d", "5d")
        self.yahoo_quote(self.idx, "SENSEX", q, now)

    def yahoo_quote(self, book, code, q, now):
        meta = q["meta"]
        prev = q["indicators"]["quote"][0]["close"][-2]
        self.accept(
            book,
            code,
            now,
            meta["regularMarketPrice"],
            prev,
            datetime.fromtimestamp(meta["regularMarketTime"], IST),
            "Yahoo · delayed",
        )

    def broker(self, now):
        token = os.getenv("UPSTOX_ACCESS_TOKEN")
        if not token:
            return
        codes = {
            "NSE_EQ|" + r["ISIN Code"]: s
            for s, r in SYMS.items()
            if r["Series"] == "EQ"
        }
        for start in range(0, len(codes), 75):
            url = "https://api.upstox.com/v2/market-quote/quotes"
            payload = request(
                url,
                params={"instrument_key": ",".join(list(codes)[start : start + 75])},
                headers={
                    "Authorization": "Bearer " + token,
                    "Accept": "application/json",
                },
                tries=2,
            ).json()
            for r in payload["data"].values():
                code = codes.get(r["instrument_token"])
                if not code or not r.get("last_trade_time"):
                    continue
                stamp = datetime.fromtimestamp(int(r["last_trade_time"]) / 1000, IST)
                self.accept(
                    self.tick,
                    code,
                    now,
                    r["last_price"],
                    r["ohlc"]["close"],
                    stamp,
                    "Upstox",
                )

    def cycle(self):
        now = datetime.now(IST)

        def attempt(fn, *args):
            try:
                return fn(*args)
            except Exception as e:
                log.warning("Provider failed %s %s", fn.__name__, type(e).__name__)

        day = attempt(self.status_check, now)
        if not day:
            self.status = "Unknown"
            self.checked = None
        if self.status == "Closed" and day:
            attempt(self.close_data, now, day)
        if self.status == "Open" or time.time() - self.last_index > 3600:
            attempt(self.index_data, now)
            self.last_index = time.time()
        if self.status == "Open":
            attempt(self.broker, now)
        if self.status in ("Open", "Unknown"):
            self.subscribed = {
                s: t for s, t in self.subscribed.items() if time.time() - t < 1200
            }
            for sym in list(self.subscribed)[-15:]:
                if self.tick.get(sym, {}).get("source") == "Upstox" and self.tick[sym][
                    "time"
                ][:10] == str(now.date()):
                    continue
                q = attempt(yahoo, sym + ".NS", "1d", "5d")
                if q:
                    attempt(self.yahoo_quote, self.tick, sym, q, now)
        if time.time() - self.last_news >= 1800:
            rows = attempt(download) or []
            updates = {}
            for row in rows:
                if row["date"] <= now.isoformat()[:16]:
                    updates.setdefault(row["symbol"], []).append(row)
            if updates:
                attempt(score_news, updates, self.bars, MODEL_DIR)
                self.news = list(
                    dedup(
                        [r for v in updates.values() for r in v if "event" in r]
                        + self.news
                    )
                )[:200]
            self.last_news = time.time()
        dump(
            self.cache,
            dict(
                stock=self.tick,
                index=self.idx,
                base=self.snapshot["date"],
                news=self.news,
                history=self.history,
            ),
        )

    def get(self):
        now = datetime.now(IST)
        checked = self.checked
        status = (
            self.status
            if checked
            and (now - datetime.fromisoformat(checked)).total_seconds()
            <= max(int(os.getenv("REFRESH_INTERVAL", "300")) * 2, 600)
            else "Unknown"
        )
        return dict(
            status=status,
            checked=checked,
            stocks=dict(self.tick),
            indices=dict(self.idx),
            asof=self.snapshot["date"],
            broker=bool(os.getenv("UPSTOX_ACCESS_TOKEN")),
        )
