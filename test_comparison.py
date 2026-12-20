"""Regression tests for matched-window comparisons."""

import os
import unittest

os.environ["REFRESH_INTERVAL"] = "0"
os.environ["LLM_PROVIDER"] = "extractive"
from fastapi.testclient import TestClient
from main import app, bars, stocks, snapshot


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(app)
        self.addCleanup(self.client.close)

    def test_two_stocks_and_adjusted_returns(self):
        response = self.client.get(
            "/api/compare", params={"symbols": "TCS, infy", "sessions": 63}
        )
        self.assertEqual(response.status_code, 200)
        result = response.json()
        self.assertEqual(len(result["dates"]), 64)
        self.assertEqual(result["date"], snapshot["date"])
        self.assertEqual([s["symbol"] for s in result["companies"]], ["TCS", "INFY"])
        for stock in result["companies"]:
            code = stock["symbol"]
            prices = {r[0]: r[6] for r in bars[code]}
            self.assertEqual(stock["price"], stocks[code]["price"])
            self.assertEqual(stock["returns"][0], 0)
            self.assertEqual(stock["return"], stock["returns"][-1])
            self.assertAlmostEqual(
                stock["return"],
                100 * (prices[result["dates"][-1]] / prices[result["dates"][0]] - 1),
                places=3,
            )

    def test_four_stocks_on_common_dates(self):
        codes = ["BAGMANE", "RELIANCE", "TCS", "M&M"]
        response = self.client.get(
            "/api/compare", params={"symbols": ",".join(codes), "sessions": 252}
        )
        self.assertEqual(response.status_code, 200)
        obj = response.json()
        common = set.intersection(*[{r[0] for r in bars[c]} for c in codes])
        self.assertEqual(obj["dates"], sorted(common)[-253:])
        self.assertEqual(obj["sessions"], len(obj["dates"]) - 1)
        self.assertTrue(
            all(
                len(stock["returns"]) == len(obj["dates"]) for stock in obj["companies"]
            )
        )

    def test_invalid_symbols_and_window(self):
        for codes, status in [
            ("TCS", 422),
            ("TCS,tcs", 422),
            ("INFY,", 422),
            ("TCS,ZZZNOTFOUND", 404),
            ("TCS,INFY,ITC,SBIN,RELIANCE", 422),
        ]:
            self.assertEqual(
                self.client.get("/api/compare", params={"symbols": codes}).status_code,
                status,
            )
        self.assertEqual(
            self.client.get("/api/compare?symbols=TCS,INFY&sessions=2").status_code, 422
        )
