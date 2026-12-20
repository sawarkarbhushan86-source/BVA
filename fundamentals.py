"""Normalize public consolidated filings without converting missing cells to zeros."""

import gzip
import re
from urllib.parse import parse_qs, quote, urlsplit

from lxml import html
from marketdata import CACHE


def number(v):
    try:
        return float(v.replace(",", "").replace("%", "").strip())
    except (TypeError, ValueError):
        return None


def ratio(n, d):
    if n is not None and d and d > 0:
        return round(n / d, 3)


def table(doc, section):
    rows = doc.xpath(f'(//*[@id="{section}"]//table)[1]//tr')
    if not rows:
        return []
    labels = [x.text_content().strip() for x in rows[0].xpath("./th")][1:]
    series = [{"period": q} for q in labels]
    for row in rows[1:]:
        cells = [" ".join(x.text_content().split()) for x in row.xpath("./td")]
        if not cells:
            continue
        key = cells[0].rstrip(" +")
        if len(key) > 28 or key == "Raw PDF":
            continue
        for column, val in zip(series, cells[1:]):
            column[key] = number(val)
    return series


def file_url(s):
    return "https://www.screener.in/company/" + quote(s) + "/consolidated/"


def parse(s):
    path = CACHE / "archives" / (s + ".html.gz")
    if not path.exists():
        return None
    doc = html.fromstring(
        gzip.open(path).read(), parser=html.HTMLParser(encoding="utf-8")
    )
    nse = doc.xpath(
        '//a[contains(@href,"nseindia.com/get-quotes") or contains(@href,"nseindia.com/my")]/@href'
    )
    if not any(parse_qs(urlsplit(u).query).get("symbol") == [s] for u in nse):
        raise ValueError(f"Financial statement ticker mismatch for {s}")
    if not doc.xpath('//*[@id="profit-loss"]'):
        return None
    basic = {}
    for li in doc.xpath('//*[@id="top-ratios"]/li'):
        label = "".join(li.xpath('./span[contains(@class,"name")]/text()')).strip()
        basic[label] = number("".join(li.xpath('.//span[@class="number"]/text()')))
    tables = {
        k: table(doc, k)
        for k in [
            "profit-loss",
            "balance-sheet",
            "cash-flow",
            "quarters",
            "shareholding",
        ]
    }
    hist = tables["profit-loss"]
    annual = [r for r in hist if r["period"] != "TTM"]
    if not annual:
        return None
    for r in annual:
        for k in ("balance-sheet", "cash-flow"):
            r.update(next((a for a in tables[k] if a["period"] == r["period"]), {}))
    latest = annual[-1]
    trailing = hist[-1]
    eps = trailing.get("EPS in Rs")
    quote_px = basic.get("Current Price")
    pe = basic.get("Stock P/E")
    equity = latest.get("Equity Capital")
    shares = ratio(basic.get("Market Cap"), quote_px)
    book = basic.get("Book Value")
    de = ratio(
        latest.get("Borrowings"),
        equity + latest["Reserves"]
        if equity and latest.get("Reserves") is not None
        else None,
    )
    growth = latest.get("Sales growth", latest.get("Revenue growth"))
    pledge = re.search(
        r"Promoters have pledged ([0-9.]+)% of their holding", doc.text_content(), re.I
    )
    cagr = None
    if len(annual) > 3:
        end = latest.get("EPS in Rs")
        start = annual[-4].get("EPS in Rs")
        if end and start and min(end, start) > 0:
            cagr = round(100 * ((end / start) ** (1 / 3) - 1), 2)
    ebitda = trailing.get("Operating Profit")
    metrics = dict(
        pe=pe,
        pb=ratio(quote_px, book),
        roe=basic.get("ROE"),
        roce=basic.get("ROCE"),
        cap=basic.get("Market Cap"),
        eps=eps,
        de=de,
        growth=growth,
        epsGrowth=cagr,
        peg=ratio(pe, cagr),
        fcf=latest.get("Free Cash Flow"),
        ebitda=ebitda,
        pledge=float(pledge[1]) if pledge else None,
        shares=shares,
        **{"yield": basic.get("Dividend Yield")},
    )
    announcements = []
    documents = []
    for a in doc.xpath('//*[@id="documents"]//a[@href]'):
        url = a.get("href")
        if not url.startswith("https://"):
            continue
        title = " ".join(a.text_content().split())
        when = a.xpath(".//time/@datetime")
        if when and "AnnPdfOpen" in url:
            announcements.append(
                dict(
                    title=title,
                    source="BSE filing",
                    url=url,
                    date=when[0][:16],
                    kind="Announcement",
                )
            )
        if title.startswith("Annual Report "):
            documents.append(
                dict(title=title, period=title[-4:], url=url, kind="Annual report")
            )
        if title == "Transcript":
            label = a.getparent().xpath("./div/text()")
            if label:
                documents.append(
                    dict(
                        title="Earnings call " + label[0].strip(),
                        period=label[0].strip(),
                        url=url,
                        kind="Earnings call",
                    )
                )
    return dict(
        metrics=metrics,
        annual=annual[-10:],
        quarterly=tables["quarters"][-12:],
        ownership=tables["shareholding"][-8:],
        balance=tables["balance-sheet"][-11:],
        documents=documents[:22],
        announcements=announcements,
        url=file_url(s),
    )


def flags(m, sector):
    warnings = []
    if (m.get("pledge") or 0) > 0:
        warnings.append("Reported promoter pledging above zero")
    if (m.get("de") or 0) > 2 and sector != "Financial Services":
        warnings.append("Borrowings exceed twice book equity")
    if (m.get("fcf") or 0) < 0 and sector != "Financial Services":
        warnings.append("Negative annual free cash flow")
    if (m.get("growth") or 0) < 0:
        warnings.append("Annual revenue contracted")
    if m.get("eps") is not None and m["eps"] <= 0:
        warnings.append("Non-positive earnings per share")
    return warnings


def dcf(cash, shares, growth, discount, terminal, net_debt=0, years=5):
    """All cash inputs are crore INR, shares in crore, rates as percentage points."""
    if (
        cash <= 0
        or shares <= 0
        or growth <= -100
        or terminal <= -100
        or discount <= max(0, terminal)
        or not 1 <= years <= 20
    ):
        raise ValueError(
            "Use positive cash flow and shares, and a discount rate above long-term growth."
        )
    d = 1 + discount / 100
    projected = [cash * (1 + growth / 100) ** t for t in range(1, years + 1)]
    pv = sum(v / d**t for t, v in enumerate(projected, 1))
    tv = projected[-1] * (1 + terminal / 100) / ((discount - terminal) / 100) / d**years
    return dict(
        value=round((pv + tv - net_debt) / shares, 2),
        pv=round(pv, 2),
        terminalPV=round(tv, 2),
        flows=[round(v, 2) for v in projected],
    )
