"""Local evidence retrieval and deterministic, attributed language generation."""

import re
from urllib.parse import quote

from sklearn.feature_extraction.text import TfidfVectorizer

ALIASES = {
    "RELIANCE": ["ril", "reliance"],
    "HDFCBANK": ["hdfc"],
    "INFY": ["infosys"],
    "ICICIBANK": ["icici"],
    "BHARTIARTL": ["airtel"],
    "DIVISLAB": ["divi's", "divis"],
    "ETERNAL": ["zomato"],
    "SBIN": ["sbi"],
    "TMCV": ["tata motors"],
    "SUNPHARMA": ["sun pharma"],
    "LT": ["l&t"],
    "HINDUNILVR": ["hul"],
    "KOTAKBANK": ["kotak"],
    "HCLTECH": ["hcl"],
}
SECTORS = {
    "it": "Information Technology",
    "tech": "Information Technology",
    "technology": "Information Technology",
    "bank": "Financial Services",
    "banks": "Financial Services",
    "banking": "Financial Services",
    "finance": "Financial Services",
    "pharma": "Healthcare",
    "auto": "Automobile and Auto Components",
    "fmcg": "Fast Moving Consumer Goods",
    "energy": "Oil Gas & Consumable Fuels",
    "oil": "Oil Gas & Consumable Fuels",
    "metals": "Metals & Mining",
    "telecom": "Telecommunication",
}
TOPICS = {
    "value": r"\b(value|valuation|valued|cheap\w*|expensive|undervalued|overvalued|p/?e|p/?b|multiple|earnings|eps|roe|dividend\w*|fundamental\w*|market cap|debt)\b",
    "risk": r"\b(risk\w*|volatile|volatility|beta|drawdown|safe\w*|downside|stability)\b",
    "rank": r"\b(score\w*|rank\w*|drivers?|why|xgboost|model|best|top|leading)\b",
    "move": r"\b(price\w*|close|return\w*|performance|change\w*|momentum|fall\w*|gain\w*|los\w*|move\w*|today|month|trading)\b",
    "news": r"\b(sentiment|positive|negative|bullish|bearish|neutral|headlines?|latest|news|happen\w*|developments?|updates?)\b",
}
TONE = {None: "unavailable", 1: "bullish", 0: "neutral", -1: "bearish"}


def price_url(s):
    return "https://finance.yahoo.com/quote/" + quote(s["symbol"]) + ".NS/history/"


def fmt(n, suffix=""):
    return f"{n:,.2f}" + suffix if n is not None else "unavailable"


def fragment(s, topic):
    m = s["metrics"]
    if topic == "risk":
        return (
            f"Annualized volatility was {s['vol']:.1f}% over 63 sessions. Beta against the NIFTY 50 was {s['beta']:.2f}. "
            f"The largest peak-to-trough decline over {s['sessions']} sessions was {abs(s['drawdown']):.1f}%."
        )
    if topic == "value":
        pe, peer = m["pe"], m["sectorPE"]
        if pe and pe > 0 and peer and peer > 0:
            gap = 100 * (pe / peer - 1)
            first = f"Trailing P/E is {pe:.2f}×, {abs(gap):.1f}% {'above' if gap >= 0 else 'below'} the sector median of {peer:.2f}×."
        else:
            first = f"Trailing P/E is {fmt(pe, '×')}. Sector P/E is {fmt(peer, '×')}."
        return (
            first
            + f" P/B is {fmt(m['pb'], '×')}, ROE is {fmt(m['roe'], '%')} and dividend yield is {fmt(m['yield'], '%')}. "
            f"Debt/equity is {fmt(m['de'])}. Market cap is ₹{fmt(m['cap'])} crore. EPS is ₹{fmt(m['eps'])}."
        )
    if topic == "move":
        return (
            f"The stock closed at ₹{s['price']:,.2f} ({s['pct']:+.2f}% for the day). "
            f"Historical returns were {fmt(s['month'], '%')} over 21 sessions and {fmt(s['quarter'], '%')} over 63 sessions."
        )
    if topic == "rank":
        effects = ", ".join(
            d["name"] + (" (+)" if d["positive"] else " (−)") for d in s["drivers"]
        )
        return (
            f"Ranked #{s['rank']} of 500 with a score of {s['score']:.1f}/100. "
            f"The model percentile was {s['model']:.0f} and headline sentiment was {TONE[s['tone']]}. "
            f"The strongest model effects were {effects}."
        )
    if topic == "news":
        counts = [sum(n["tone"] == i for n in s["news"]) for i in (1, 0, -1)]
        return f"Headline sentiment is {TONE[s['tone']]} across {len(s['news'])} items ({counts[0]} bullish, {counts[1]} neutral and {counts[2]} bearish)."


def term(text, keyword):
    return re.search(r"(?<!\w)" + re.escape(keyword.lower()) + r"(?!\w)", text)


class Research:
    def __init__(self, data):
        self.data = data
        self.stocks = {s["symbol"]: s for s in data["stocks"]}
        self.aliases = sorted(
            [
                (a.lower(), k)
                for k, s in self.stocks.items()
                for a in (
                    k,
                    s["company"],
                    s["name"].removesuffix(" Ltd."),
                    *ALIASES.get(k, []),
                )
            ],
            key=lambda pair: -len(pair[0]),
        )
        self.corpus = []
        for code, s in self.stocks.items():
            for topic in TOPICS:
                self.corpus.append((code, topic, fragment(s, topic), None))
            for article in s["news"]:
                self.corpus.append((code, "article", article["title"], article))
        self.vectorizer = TfidfVectorizer(
            stop_words="english", ngram_range=(1, 2), sublinear_tf=True
        )
        self.vectors = self.vectorizer.fit_transform([r[2] for r in self.corpus])

    def entities(self, q):
        found = {}
        remaining = q
        for alias, code in self.aliases:
            if (
                alias
                in (
                    "it",
                    "a",
                    "an",
                    "the",
                    "in",
                    "all",
                    "on",
                    "can",
                    "idea",
                    "risk",
                    "value",
                    "growth",
                    "market",
                    "news",
                    "buy",
                    "price",
                    "cash",
                    "returns",
                    "sales",
                    "stock",
                )
                and alias != "idea"
            ):
                continue
            hit = term(remaining, alias)
            if hit:
                found.setdefault(code, hit.start())
                remaining = (
                    remaining[: hit.start()] + " " * len(alias) + remaining[hit.end() :]
                )
        return sorted(found, key=found.get)[:4], remaining

    def answer(self, question, context=None):
        q = question.casefold().replace("’", "'")
        codes, remaining = self.entities(q)
        topics = [name for name, expr in TOPICS.items() if re.search(expr, remaining)]
        market = re.search(
            r"\b(market|overall|nifty|stocks|companies|equities|sectors)\b", remaining
        )
        if (
            not codes
            and context in self.stocks
            and not market
            and not re.search(
                r"\b(top|best|highest|lowest|which|leaders|gainers|losers)\b", q
            )
        ):
            codes = [context]
        refs, sections = [], []

        def cite(title, url):
            item = {"name": title, "url": url}
            if item not in refs:
                refs.append(item)
            return refs.index(item) + 1

        def add(text, *sources):
            sections.append(dict(text=text, cites=list(sources)))

        def response():
            return dict(
                sections=sections, sources=refs, symbols=codes, date=self.data["date"]
            )

        if re.search(
            r"\b(buy|sell|invest|recommend|predict|forecast|target price)\b", q
        ):
            add(
                "I can compare historical evidence, but I can’t recommend trades or forecast prices."
            )
        if (
            not codes
            and "news" in topics
            and re.search(r"\b(market|overall|nifty)\b", q)
            and "stocks" not in q
        ):
            stories = {n["url"]: n for s in self.stocks.values() for n in s["news"]}
            scored = [n for n in stories.values() if n.get("tone") is not None]
            if not scored:
                add("No sentiment scores are available for these headlines.")
                return response()
            pos, mid, neg = [sum(n["tone"] == i for n in scored) for i in (1, 0, -1)]
            add(
                f"Of {len(scored)} scored headlines, {pos} were bullish, {mid} neutral and {neg} bearish. The sentiment score is {round(50 + 50 * (pos - neg) / len(scored))}/100. It measures headline tone, not future returns.",
                cite("Headline sample", "/#news"),
            )
            for n in sorted(stories.values(), key=lambda a: a["date"], reverse=True)[
                :2
            ]:
                add(n["title"], cite(n["source"], n["url"]))
            return response()
        if not codes and (
            "nifty 50" in q
            or "sensex" in q
            or "india vix" in q
            or "nifty bank" in q
            or "bank nifty" in q
        ):
            for index in self.data["indices"]:
                if term(q, index["company"]) or (
                    index["symbol"] == "^NSEBANK" and "bank nifty" in q
                ):
                    add(
                        f"{index['company']} closed at {index['price']:,.2f}, a one-day change of {index['pct']:+.2f}%.",
                        cite(
                            "Yahoo Finance",
                            "https://finance.yahoo.com/quote/"
                            + quote(index["symbol"])
                            + "/history/",
                        ),
                    )
            return response()
        if not codes:
            pool = list(self.stocks.values())
            sectors = {s["sector"].lower(): s["sector"] for s in pool}
            sector = next(
                (v for k, v in {**sectors, **SECTORS}.items() if term(q, k)), None
            )
            if sector:
                pool = [s for s in pool if s["sector"] == sector]
            if any(term(q, w) for w in ["bank", "banks", "banking"]):
                pool = [s for s in pool if "bank" in s["company"].lower()]
            if (
                not sector
                and not market
                and not re.search(
                    r"\b(top|best|riskiest|highest|lowest|leaders?|gainers?|losers?|rankings?|safest)\b",
                    q,
                )
            ):
                add(
                    "I couldn’t match that question to the Nifty 500 research snapshot. Try a company name or NSE ticker, a sector, or “Which stocks have the lowest volatility?”"
                )
                return response()
            reverse = bool(re.search(r"\b(high\w*|most|riskiest|expensive)\b", q))
            if "risk" in topics:
                key = "beta" if term(q, "beta") else "vol"
                pool.sort(key=lambda s: s[key], reverse=reverse)
                label = ("Highest" if reverse else "Lowest") + (
                    " market beta" if key == "beta" else " annualized volatility"
                )
                topics = ["risk"]
            elif "value" in topics:
                key = "yield" if "dividend" in q else "roe" if "roe" in q else "pe"
                if key in ["yield", "roe"] and not re.search(
                    "lowest|least|smallest", q
                ):
                    reverse = True
                pool = [s for s in pool if (s["metrics"][key] or 0) > 0]
                pool.sort(key=lambda s: s["metrics"][key], reverse=reverse)
                label = (
                    ("Highest" if reverse else "Lowest positive")
                    + " "
                    + {"pe": "trailing P/E", "yield": "dividend yield", "roe": "ROE"}[
                        key
                    ]
                )
                topics = ["value"]
            elif "move" in topics and re.search("gainer|loser|riser|fall|return", q):
                reverse = not re.search("loser|fall|lowest", q)
                key = "month" if "month" in q else "pct"
                pool.sort(key=lambda s: s[key], reverse=reverse)
                label = ("Highest" if reverse else "Lowest") + (
                    " 21-session returns" if key == "month" else " one-day changes"
                )
                topics = ["move"]
            elif "news" in topics:
                reverse = not re.search("negative|bearish", q)
                pool = [
                    s for s in pool if any(n.get("tone") is not None for n in s["news"])
                ]
                pool.sort(
                    key=lambda s: (
                        sum(n.get("tone") or 0 for n in s["news"])
                        / sum(n.get("tone") is not None for n in s["news"])
                    ),
                    reverse=reverse,
                )
                label = (
                    "Most positive headlines" if reverse else "Most negative headlines"
                )
                topics = ["news"]
            else:
                label = "Top experimental scores"
                topics = ["rank"]
            count = re.search(r"\btop (\d+)\b", q)
            codes = [
                s["symbol"] for s in pool[: min(10, int(count[1])) if count else 3]
            ]
            add(label + " in " + (sector or "the Nifty 500 sample") + ".")
        comparison = len(codes) > 1
        similarity = (
            (self.vectors @ self.vectorizer.transform([remaining]).T).toarray().ravel()
        )
        if not topics:
            topics = (
                ["value", "risk"] if comparison else ["move", "value", "risk", "news"]
            )
        if (
            comparison
            and "value" in topics
            and all(self.stocks[c]["metrics"]["pe"] for c in codes)
        ):
            low = min(codes, key=lambda c: self.stocks[c]["metrics"]["pe"])
            add(
                f"{low} has the lowest trailing P/E in this comparison. Differences in business mix and earnings growth can affect the multiple.",
                *(cite(k + " · financials", self.stocks[k]["url"]) for k in codes),
            )
        for code in codes:
            s = self.stocks[code]
            docs = [
                (float(similarity[i]), topic, text, n)
                for i, (k, topic, text, n) in enumerate(self.corpus)
                if k == code
            ]
            selected = {topic: text for _, topic, text, n in docs if topic in topics}
            for topic in topics:
                text = selected[topic]
                if topic == "value":
                    ref = cite(code + " · financials", s["url"])
                elif topic in ["rank", "news"]:
                    ref = cite(
                        code
                        + " · "
                        + ("Model breakdown" if topic == "rank" else "Headlines"),
                        "/#stock/" + quote(code),
                    )
                else:
                    ref = cite(code + " · Yahoo Finance", price_url(s))
                add(f"{code} · {text}", ref)
            if "news" in topics or (not comparison and "rank" in topics):
                related = sorted(
                    [d for d in docs if d[3]],
                    key=lambda d: (round(d[0], 2), d[3]["date"]),
                    reverse=True,
                )
                for _, topic, title, article in related[
                    : 1 if comparison or len(topics) > 1 else 3
                ]:
                    add(
                        article["date"][:10] + " · " + title,
                        cite(article["source"], article["url"]),
                    )
        if len(codes) == 2 and "risk" in topics:
            calmer = min(codes, key=lambda k: self.stocks[k]["vol"])
            other = next(k for k in codes if k != calmer)
            delta = self.stocks[other]["vol"] - self.stocks[calmer]["vol"]
            if delta:
                add(
                    f"{calmer} had lower annualized volatility by {delta:.2f} percentage points. This measures past price swings and does not capture every business risk.",
                    *(
                        cite(k + " · Yahoo Finance", price_url(self.stocks[k]))
                        for k in codes
                    ),
                )
        if "rank" in topics:
            add(
                "The score uses 90% XGBoost rank, 5% fundamentals and 5% FinBERT tone. Missing components are excluded and weights renormalized. It is experimental and does not estimate a probability of return.",
                cite("Methodology", "/#method"),
            )
        return response()
