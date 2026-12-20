"""Offline end-to-end checks on every export, quote, and statement."""

import os
import sys
from pathlib import Path

os.environ.update(REFRESH_INTERVAL="0", LLM_PROVIDER="extractive")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import fitz
from main import pdf, stocks, bars, financial, forecasts, stories, validation, assistant
from marketdata import SYMS

assert set(stocks) == set(SYMS) == set(financial) == set(bars) == set(forecasts)
for sym, stock in stocks.items():
    assert stock["price"] > 0 and stock["price"] == bars[sym][-1][4]
    assert bars[sym][-1][0] == validation["asof"]
    assert stock["sector"] == SYMS[sym]["Industry"]
    with fitz.open(stream=pdf(sym).body, filetype="pdf") as doc:
        assert len(doc) == 1 and "Experimental" in doc[0].get_text(), sym
        assert len(doc[0].get_links()) >= 3, sym
print("Validated", len(stocks), "companies and PDF reports")
print("Ten annual periods", sum(len(f["annual"]) == 10 for f in financial.values()))
print("Quarterly results", sum(bool(f["quarterly"]) for f in financial.values()))
print("Shareholdings", sum(bool(f["ownership"]) for f in financial.values()))
print("Unique linked stories", len(stories))
print("Classified stories", sum(a.get("tone") is not None for a in stories))
print("Observable impacts", sum(a.get("impact") is not None for a in stories))
print("PDF passages", len(assistant.passages))
print("Daily bars", sum(map(len, bars.values())))
print(
    "Predictions by horizon",
    {h: sum(h in v for v in forecasts.values()) for h in ["7", "30", "90"]},
)
