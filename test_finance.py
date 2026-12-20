import json
import os
import secrets
import tempfile
import unittest
from datetime import datetime, timedelta
from unittest.mock import patch

os.environ["REFRESH_INTERVAL"] = "0"
os.environ["LLM_PROVIDER"] = "extractive"
import accounts
import fitz
import numpy as np
import pandas as pd
from fastapi import HTTPException
from fastapi.testclient import TestClient
from feeds import Feeds
from fundamentals import dcf
from main import (
    app,
    assistant,
    bars,
    financial,
    forecasts,
    snapshot,
    stocks,
    validation,
)
from marketdata import IST
from news import dedup, impact
from portfolio import lots, risk_stats
from validation import backtest, make_features, metrics


class Finance(unittest.TestCase):
    def test_perpetuity(self):
        for years in (1, 5, 10):
            val = dcf(100, 10, 0, 10, 0, years=years)
            self.assertAlmostEqual(val["value"], 100)
        self.assertEqual(dcf(100, 10, 0, 10, 0, net_debt=300)["value"], 70)
        with self.assertRaises(ValueError):
            dcf(1, 10, 0, 5, 5)

    def test_lots(self):
        def row(n, p, f, side):
            return dict(
                ticker="ABC",
                quantity=n,
                price_paise=p * 100,
                fees_paise=f * 100,
                side=side,
            )

        inv, pnl = lots(
            [row(10, 100, 10, "BUY"), row(5, 120, 5, "BUY"), row(12, 150, 12, "SELL")]
        )
        self.assertEqual(inv, {"ABC": (3, 363.0)})
        self.assertEqual(pnl, 536)
        with self.assertRaises(HTTPException):
            lots([row(1, 5, 1, "SELL")])

    def test_correlations(self):
        r = pd.DataFrame(
            {"a": [0.01, -0.02, 0.03, -0.01], "b": [0.02, -0.04, 0.06, -0.02]}
        )
        result = risk_stats(r, np.array([0.5, 0.5]), r.a)
        self.assertEqual(result["correlation"][0][1], 1)
        self.assertAlmostEqual(result["beta"], 1.5)
        self.assertAlmostEqual(sum(result["allocation"]), 100, places=1)

    def test_drawdown(self):
        r = np.array([0.1, -0.25, 0.1])
        m = metrics(r, r)
        self.assertEqual(m["Max drawdown"], -25)
        self.assertEqual(m["Beta"], 1)
        self.assertEqual(m["Alpha"], 0)
        self.assertEqual(m["Return"], -9.25)
        self.assertEqual(metrics([0] * 252)["CAGR"], 0)

    def test_execution_and_costs(self):
        p = pd.DataFrame({"held": [100.0, 150.0, 165.0, 165.0]})
        ret, _ = backtest({0: ["held"]}, p, None, 100)
        np.testing.assert_allclose(ret, [-0.01, 0.1, 0], atol=1e-9)
        p.loc[3, "held"] = np.nan
        ret, stats = backtest({0: ["held"]}, p, None, 0)
        self.assertEqual(ret.iloc[-1], -1)
        self.assertEqual(stats["writeOffs"], 1)

    def test_causal_features(self):
        p = pd.DataFrame({"s": np.arange(1, 101, dtype=float)})
        x = make_features(p, p)
        p.loc[95, "s"] = 12345
        for name, y in make_features(p, p).items():
            pd.testing.assert_frame_equal(x[name].iloc[:95], y.iloc[:95])

    def test_all_horizons(self):
        self.assertEqual(len(forecasts), 500)
        for h in ["7", "30", "90"]:
            folds = validation["horizons"][h]["folds"]
            self.assertEqual(len(folds), 5)
            self.assertTrue(
                all(r["lastLabel"] < r["first"] <= r["last"] for r in folds)
            )
            self.assertTrue(
                all(a["last"] < b["first"] for a, b in zip(folds, folds[1:]))
            )
            for f in forecasts.values():
                if h in f:
                    self.assertLess(f[h]["low"], f[h]["high"])
        for s in forecasts.values():
            self.assertAlmostEqual(
                sum(s["shap"].values()) + s["intercept"], s["margin"], delta=0.00001
            )

    def test_bars_and_actions(self):
        self.assertEqual(set(bars), set(stocks))
        for sym, rows in bars.items():
            self.assertTrue(
                all(
                    0 < l <= min(o, c) + 0.02
                    and max(o, c) <= h + 0.02
                    and vol >= 0
                    and adj > 0
                    for d, o, h, l, c, vol, adj in rows
                )
            )
            self.assertEqual(rows[-1][4], stocks[sym]["price"])
            self.assertEqual(len(rows), len(set(row[0] for row in rows)))
        if snapshot["date"] == "2026-12-18":
            self.assertEqual(stocks["CHOICEIN"]["previous"], 773.25 / 2)
            self.assertEqual(stocks["CHOICEIN"]["pct"], 1.07)

    def test_model_data(self):
        self.assertTrue(len(financial) > 400)
        self.assertTrue(all(len(r["annual"]) <= 10 for r in financial.values()))
        self.assertEqual(
            len(set(validation["backtest"]["dates"])),
            len(validation["backtest"]["dates"]),
        )
        for series in validation["backtest"]["series"].values():
            self.assertAlmostEqual(
                series["curve"][-1] - 100, series["metrics"]["Return"], delta=0.001
            )

    def test_news_dedup(self):
        a = {
            "title": "FY results",
            "date": "2025-01-01",
            "url": "https://example.org/a",
        }
        self.assertEqual(
            len(
                list(
                    dedup(
                        [
                            a,
                            dict(
                                a, title="earnings", url=a["url"] + "?utm_source=email"
                            ),
                        ]
                    )
                )
            ),
            1,
        )
        self.assertIsNone(impact(a, []))

    def test_quote_safeguards(self):
        feed = Feeds(snapshot, bars)
        now = datetime.now(IST)
        book = {}
        for price in [0, -1, np.nan, float("inf")]:
            feed.accept(book, "TCS", now, price, 111.0, now, "test")
        self.assertFalse(book)
        feed.accept(book, "TCS", now, 120, 100, now, "test")
        feed.accept(book, "TCS", now, 200, 100, now - timedelta(seconds=30), "test")
        self.assertEqual(book["TCS"]["pct"], 20)
        feed.accept(book, "TCS", now, 200, 100, now + timedelta(hours=4), "test")
        self.assertEqual(book["TCS"]["price"], 120)

    def test_retrieval(self):
        a = assistant.query(
            "What about its annual revenue?", history=["Tell me about Infosys"]
        )
        self.assertEqual(a["symbols"], ["INFY"])
        self.assertTrue(a["sources"])
        b = assistant.query("What did Infosys say about AI on its earnings call?")
        self.assertIn("#page=", b["sources"][0]["url"])
        c = assistant.query("Reliance earnings call")
        self.assertIn("not indexed", c["sections"][0]["text"])

    def test_generated_number_rejected(self):
        with (
            patch("assistant.provider", return_value="test"),
            patch(
                "assistant.generate",
                return_value="TCS volatility is 986543.55 percent.",
            ),
        ):
            x = assistant.query("TCS volatility")
            self.assertNotIn("986543", json.dumps(x))

    def test_verbatim_document_evidence(self):
        with (
            patch("assistant.provider", return_value="test"),
            patch("assistant.generate", return_value="1"),
        ):
            result = assistant.query(
                "What did Infosys say about AI in its earnings call?"
            )
        excerpt = result["sections"][0]
        source = result["sources"][excerpt["cites"][0] - 1]
        self.assertIn("#page=", source["url"])
        self.assertTrue(excerpt.get("summary"))
        self.assertTrue(
            any(
                excerpt["text"][1:-1] in s["text"] and s["cites"] == excerpt["cites"]
                for s in result["sections"][1:]
            )
        )
        with (
            patch("assistant.provider", return_value="test"),
            patch(
                "assistant.generate",
                return_value="A significant impact on growth is expected.",
            ),
        ):
            rejected = assistant.query(
                "What did Infosys say about AI in its earnings call?"
            )
        self.assertEqual(rejected["engine"], "Extractive")

    def test_provider_failure_and_dates(self):
        with (
            patch("assistant.provider", return_value="test"),
            patch("assistant.generate", side_effect=TimeoutError),
        ):
            obj = assistant.query("Infosys news")
        self.assertEqual(obj["engine"], "Extractive")
        self.assertTrue(
            any(
                src["dateType"] == "published" and src["date"] for src in obj["sources"]
            )
        )
        self.assertTrue(any(src["dateType"] == "as of" for src in obj["sources"]))

    def test_quote_cache_fallback(self):
        feed = Feeds(snapshot, bars)
        now = datetime.now(IST)
        feed.accept(feed.tick, "TCS", now, 120, 100, now, "test")
        with tempfile.TemporaryDirectory() as folder:
            feed.cache = accounts.Path(folder) / "cache.json"
            with (
                patch("feeds.request", side_effect=TimeoutError),
                patch("feeds.download", return_value=[]),
            ):
                feed.cycle()
            self.assertEqual(feed.get()["status"], "Unknown")
            self.assertEqual(
                json.loads(feed.cache.read_text())["stock"]["TCS"]["price"], 120
            )

    def test_pdf(self):
        with TestClient(app) as cl:
            for c in ("RELIANCE", "HDFCBANK", "BAGMANE"):
                response = cl.get("/api/reports/" + c)
                with fitz.open(stream=response.content, filetype="pdf") as pdf:
                    self.assertEqual(len(pdf), 1)
                    self.assertIn("Experimental", pdf[0].get_text())
                    self.assertGreaterEqual(len(pdf[0].get_links()), 3)


class Isolation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = patch.multiple(
            accounts, DB="", FILE=accounts.Path(self.tmp.name) / "test.db"
        )
        self.db.start()
        accounts.attempts.clear()
        self.a = TestClient(app).__enter__()
        self.b = TestClient(app)
        self.login = {"username": "researcher", "password": secrets.token_hex(14)}
        self.assertEqual(
            self.a.post("/api/auth/register", json=self.login).status_code, 200
        )

    def tearDown(self):
        self.a.__exit__(None, None, None)
        self.b.close()
        self.db.stop()
        self.tmp.cleanup()

    def test_private_state(self):
        self.assertEqual(self.b.get("/api/portfolio").status_code, 401)
        self.assertEqual(
            self.a.put(
                "/api/preferences",
                json={"watchlist": ["TCS"], "screens": {"growth": {"score": 60}}},
            ).status_code,
            200,
        )
        self.assertEqual(self.a.get("/api/account").json()["watchlist"], ["TCS"])
        self.b.post(
            "/api/auth/register", json={**self.login, "username": "independent"}
        )
        self.assertEqual(self.b.get("/api/account").json()["watchlist"], [])
        self.assertEqual(self.a.post("/api/auth/logout", json={}).status_code, 200)
        self.assertIsNone(self.a.get("/api/account").json()["user"])
        self.assertEqual(
            self.a.post("/api/auth/login", json=self.login).status_code, 200
        )
        self.assertEqual(
            self.a.get("/api/account").json()["screens"]["growth"]["score"], 60
        )

    def test_trade_rollback(self):
        row = dict(
            ticker="TCS",
            quantity=10,
            side="BUY",
            price="100.00",
            fees="3.00",
            trade_date=snapshot["date"],
        )
        self.assertEqual(self.a.post("/api/trades", json=row).status_code, 200)
        self.assertEqual(
            self.a.post(
                "/api/trades", json={**row, "side": "SELL", "quantity": 11}
            ).status_code,
            422,
        )
        account = self.a.get("/api/portfolio").json()
        self.assertEqual(account["invested"], 1003)
        self.assertEqual(len(account["history"]), 1)

    def test_cross_origin_and_secret_redaction(self):
        self.assertEqual(
            self.a.post(
                "/api/auth/logout",
                headers={"Origin": "https://invalid.example"},
                json={},
            ).status_code,
            403,
        )
        r = self.a.post(
            "/api/auth/login", json={"username": "researcher", "password": "short"}
        )
        self.assertEqual(r.status_code, 422)
        self.assertNotIn("short", r.text)
