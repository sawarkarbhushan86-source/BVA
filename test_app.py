"""Run with python -m unittest -v from the project directory."""

import os
import unittest

os.environ["REFRESH_INTERVAL"] = "0"
os.environ["LLM_PROVIDER"] = "extractive"
import io
import json
import zipfile

from fastapi.testclient import TestClient
from main import BASE, app, snapshot, stocks, stories
from sentiment import classify

client = TestClient(app)


class DashboardTests(unittest.TestCase):
    def test_coverage(self):
        overview = client.get("/api/overview").json()
        self.assertEqual(len(stocks), 500)
        self.assertEqual(len(overview["indices"]), 19)
        self.assertEqual([s["rank"] for s in overview["stocks"]], list(range(1, 501)))
        for stock in stocks.values():
            if stock["logo"]:
                self.assertTrue((BASE / "static/logos" / stock["logo"]).is_file())
            self.assertTrue(0 <= stock["score"] <= 100)
            self.assertTrue(stock["vol"] >= 0)
            self.assertEqual(len(stock["drivers"]), 5)

    def test_close_order_and_daily_move(self):
        for row in [*stocks.values(), *snapshot["indices"]]:
            prior, current = row["history"][-2:]
            self.assertEqual(current[0], snapshot["date"])
            self.assertEqual(current[1], row["price"])
            self.assertAlmostEqual(
                current[1] - row.get("previous", prior[1]), row["change"], delta=0.00501
            )
            self.assertAlmostEqual(
                (current[1] / row.get("previous", prior[1]) - 1) * 100,
                row["pct"],
                delta=0.00501,
            )

    def test_filter(self):
        query = client.get(
            "/api/stocks", params={"sector": "Information Technology", "minimum": 10}
        ).json()
        self.assertTrue(query)
        self.assertTrue(
            all(
                s["sector"] == "Information Technology" and s["score"] >= 10
                for s in query
            )
        )
        self.assertEqual(client.get("/api/stocks/M%26M").json()["symbol"], "M&M")
        self.assertEqual(client.get("/api/stocks/NOTASTOCK").status_code, 404)

    def test_headlines(self):
        self.assertEqual(len(stories), len(set(n["url"] for n in stories)))
        self.assertTrue(all(n["date"][:10] <= snapshot["built"][:10] for n in stories))
        for article in client.get("/api/news?symbol=TCS&tone=1").json():
            self.assertEqual(article["tone"], 1)
            self.assertIn("TCS", article["symbols"])

    def test_tone(self):
        for sentence, result in [
            ("Revenue rises with strong growth", 1),
            ("Company denies growth", -1),
            ("Profit falls after weak quarter", -1),
            ("Losses narrow", 1),
            ("Board meets on Friday", 0),
        ]:
            self.assertEqual(classify(sentence), result)

    def test_research(self):
        for question, symbols in [
            ("Compare TCS with Infosys", ["TCS", "INFY"]),
            ("Reliance risk", ["RELIANCE"]),
            ("Infosys news", ["INFY"]),
            ("HDFC Bank valuation", ["HDFCBANK"]),
            ("M&M and ITC P/E", ["M&M", "ITC"]),
        ]:
            answer = client.post("/api/ask", json={"question": question}).json()
            self.assertEqual(answer["symbols"], symbols)
            self.assertTrue(answer["sources"])
            for section in answer["sections"]:
                self.assertTrue(
                    all(0 < i <= len(answer["sources"]) for i in section["cites"])
                )
        self.assertEqual(
            client.post("/api/ask", json={"question": ""}).status_code, 422
        )
        self.assertEqual(
            client.post("/api/ask", json={"question": "Unknown Co."}).json()["sources"],
            [],
        )

    def test_sector_ranking(self):
        answer = client.post(
            "/api/ask", json={"question": "Which stocks rank highest in IT?"}
        ).json()
        self.assertEqual(
            answer["symbols"],
            [s for s in stocks if stocks[s]["sector"] == "Information Technology"][:3],
        )

    def test_archive(self):
        archive = zipfile.ZipFile(io.BytesIO(client.get("/download").content))
        self.assertIsNone(archive.testzip())
        self.assertEqual(
            json.loads(archive.read("bharat-value-ai/data/research.json")), snapshot
        )
        self.assertTrue(
            all(
                ".cache" not in name
                and not name.endswith("/.env")
                and ".state/" not in name
                for name in archive.namelist()
            )
        )


if __name__ == "__main__":
    unittest.main()
