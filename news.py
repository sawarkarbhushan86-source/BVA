"""Source-preserving headline ingestion. No model substitution on missing weights."""

import re
from email.utils import parsedate_to_datetime
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from xml.etree import ElementTree

from marketdata import CACHE, IST, SYMS, dump, read, request
from sentiment import event, finbert

FEED = "https://economictimes.indiatimes.com/markets/stocks/rssfeeds/2146842.cms"
FILINGS = "https://www.nseindia.com/api/corporate-announcements?index=equities"


def canonical(url):
    u = urlsplit(url)
    args = [(k, v) for k, v in parse_qsl(u.query) if not k.startswith("utm_")]
    return urlunsplit(
        (u.scheme, u.netloc.lower(), u.path.rstrip("/"), urlencode(args), "")
    )


def key(title):
    return re.sub("[^a-z0-9]+", "", title.lower())


def dedup(rows):
    used = set()
    titles = set()
    for r in sorted(rows, key=lambda a: a["date"], reverse=True):
        url = canonical(r["url"])
        t = key(r["title"])
        if not url.startswith("https://") or not t or t in titles or url in used:
            continue
        used.add(url)
        titles.add(t)
        yield r


def download():
    out = []
    try:
        rows = request(FILINGS).json()
        for r in rows:
            s = r.get("symbol")
            if (
                s not in SYMS
                or r.get("sm_isin") != SYMS[s]["ISIN Code"]
                or not r.get("attchmntFile")
            ):
                continue
            title = r.get("attchmntText") or r.get("desc")
            if title:
                out.append(
                    dict(
                        title=title,
                        source="NSE filing",
                        date=r["sort_date"][:16].replace(" ", "T"),
                        symbol=s,
                        url=r["attchmntFile"],
                        kind="Announcement",
                    )
                )
    except Exception as exc:
        from marketdata import LOG

        LOG.warning("NSE feed unavailable %s", type(exc).__name__)
    try:
        root = ElementTree.fromstring(request(FEED).content)
        for item in root.findall(".//item"):
            title = item.findtext("title") or ""
            for code, info in SYMS.items():
                company = info["Company Name"].removesuffix(" Ltd.")
                names = (
                    [company, code]
                    if len(code) > 3 or code in ["TCS", "SBI", "ITC"]
                    else [company]
                )
                if any(
                    len(n) > 2
                    and re.search(r"(?<!\w)" + re.escape(n) + r"(?!\w)", title, re.I)
                    for n in names
                ):
                    date = (
                        parsedate_to_datetime(item.findtext("pubDate"))
                        .astimezone(IST)
                        .strftime("%Y-%m-%dT%H:%M")
                    )
                    out.append(
                        dict(
                            title=title,
                            symbol=code,
                            source="Economic Times",
                            date=date,
                            url=item.findtext("link"),
                            kind="News",
                        )
                    )
    except Exception as exc:
        from marketdata import LOG

        LOG.warning("News feed unavailable %s", type(exc).__name__)
    return out


def impact(row, bars):
    # Close after publication to close five trading sessions later.
    i = next((i for i, b in enumerate(bars) if b[0] > row["date"][:10]), len(bars))
    if i + 5 < len(bars):
        return round(100 * (bars[i + 5][6] / bars[i][6] - 1), 2)


def score_news(articles, bars, model_dir):
    p = CACHE / "news_scores.json"
    scores = read(p) if p.exists() else {}
    missing = list(
        dict.fromkeys(
            r["title"]
            for rows in articles.values()
            for r in rows
            if r["title"] not in scores
        )
    )
    if missing and (model_dir / "model_quantized.onnx").exists():
        scores.update(zip(missing, finbert(missing, model_dir)))
        dump(p, scores)
    for sym, rows in articles.items():
        for r in rows:
            r["tone"], r["certainty"] = scores.get(
                r["title"], (r.get("tone"), r.get("certainty"))
            )
            r["event"] = event(r["title"])
            r["impact"] = impact(r, bars[sym])
    return articles
