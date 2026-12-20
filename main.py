import json
import logging
import os
import threading
import time
from collections import Counter
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from urllib.parse import urlsplit
from zipfile import ZIP_DEFLATED, ZipFile

from dotenv import load_dotenv

BASE = Path(__file__).resolve().parent
load_dotenv(BASE / ".env")
from collections import defaultdict
from copy import copy

from accounts import connect, init, ledger, require, router
from assistant import Assistant, provider
from comparison import comparison
from fastapi import Depends, FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from feeds import Feeds
from fundamentals import dcf
from marketdata import DATA, read
from news import canonical, key
from portfolio import account_view
from pydantic import BaseModel, Field
from reports import brief
from research import Research


class Structured(logging.Formatter):
    def format(self, r):
        return json.dumps(
            dict(level=r.levelname, event=r.getMessage(), at=int(r.created))
        )


log = logging.getLogger("bharat")
handler = logging.StreamHandler()
handler.setFormatter(Structured())
log.addHandler(handler)
log.setLevel(logging.INFO)
log.propagate = False
snapshot = read(DATA / "research.json")
bars = read(DATA / "ohlcv.json.gz")
financial = read(DATA / "statements.json.gz")
forecasts = read(DATA / "forecasts.json")
validation = read(DATA / "validation.json")
stocks = {s["symbol"]: s for s in snapshot["stocks"]}
if not (
    len(stocks) == 500
    and set(stocks) == set(bars) == set(forecasts)
    and validation["asof"] == snapshot["date"]
):
    raise RuntimeError("Inconsistent research files")
assistant = Assistant(snapshot, financial)
feeds = Feeds(snapshot, bars)
listings = [
    {k: v for k, v in s.items() if k not in ("history", "news", "drivers", "flags")}
    for s in stocks.values()
]

indexed_news = None


def merge_news():
    global stories, counts, assistant, indexed_news
    if indexed_news is feeds.news:
        return
    urls = {}
    titles = {}
    pool = [(n["symbol"], n) for n in feeds.news] + [
        (s["symbol"], n) for s in stocks.values() for n in s["news"]
    ]
    for code, n in pool:
        url = canonical(n["url"])
        title = key(n["title"])
        item = urls.get(url) or titles.get(title)
        if not item:
            item = {**n, "symbols": []}
        if code not in item["symbols"]:
            item["symbols"].append(code)
        urls[url] = titles[title] = item
    stories = sorted(
        {id(v): v for v in urls.values()}.values(),
        key=lambda n: n["date"],
        reverse=True,
    )
    counts = Counter(n["tone"] for n in stories if n.get("tone") is not None)
    if feeds.news:
        linked = defaultdict(list)
        for article in stories:
            for symbol in article["symbols"]:
                linked[symbol].append(article)
        merged = []
        for s in stocks.values():
            selected = linked[s["symbol"]][:25]
            tones = [r["tone"] for r in selected if r.get("tone") is not None]
            mean = sum(tones) / len(tones) if tones else None
            tone = (
                None
                if mean is None
                else 1
                if mean >= 0.2
                else -1
                if mean <= -0.2
                else 0
            )
            merged.append({**s, "news": selected, "tone": tone})
        updated = copy(assistant)
        updated.research = Research({**snapshot, "stocks": merged})
        assistant = updated
    indexed_news = feeds.news


merge_news()


@asynccontextmanager
async def lifespan(app):
    init()
    stop = threading.Event()

    def poll():
        while not stop.is_set():
            try:
                feeds.cycle()
                merge_news()
                log.info(
                    "quotes refreshed count=%d state=%s", len(feeds.tick), feeds.status
                )
            except Exception as exc:
                log.warning("refresh failed %s", type(exc).__name__)
            stop.wait(max(60, int(os.getenv("REFRESH_INTERVAL", "300"))))

    if os.getenv("REFRESH_INTERVAL", "300") != "0":
        threading.Thread(target=poll, daemon=True).start()
    yield
    stop.set()


app = FastAPI(title="Bharat Value AI", version="2.1", lifespan=lifespan)
app.state.symbols = set(stocks)
app.state.bars = bars
app.add_middleware(GZipMiddleware, minimum_size=1400)
app.include_router(router)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")


@app.middleware("http")
async def safeguards(request: Request, call_next):
    started = time.monotonic()
    if request.method not in ("GET", "HEAD", "OPTIONS"):
        origin = request.headers.get("origin")
        allowed = {request.url.hostname, os.getenv("PUBLIC_HOST")} - {"", None}
        try:
            blocked = bool(origin and urlsplit(origin).hostname not in allowed)
        except ValueError:
            blocked = True
        if request.headers.get("sec-fetch-site") == "cross-site" or blocked:
            return JSONResponse({"detail": "Origin not allowed"}, 403)
        if "application/json" not in request.headers.get("content-type", ""):
            return JSONResponse({"detail": "JSON required"}, 415)
        if int(request.headers.get("content-length", "0")) > 80000:
            return JSONResponse({"detail": "Input too large"}, 413)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    if not request.url.path.startswith("/static/"):
        response.headers["Cache-Control"] = "no-store"
        log.info(
            "%s %s %d %dms",
            request.method,
            request.scope.get("route").path
            if request.scope.get("route")
            else "unmatched",
            response.status_code,
            int(1000 * (time.monotonic() - started)),
        )
    return response


@app.exception_handler(RequestValidationError)
async def invalid(request, exc):
    first = exc.errors()[0]
    return JSONResponse({"detail": str(first["loc"][-1]) + " · " + first["msg"]}, 422)


@app.exception_handler(Exception)
async def failed(request, exc):
    log.error("request failure %s", type(exc).__name__)
    return JSONResponse({"detail": "Request failed. Saved research is unchanged."}, 500)


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(BASE / "static/index.html")


@app.get("/health")
def health():
    return dict(
        status="ok",
        coverage=len(stocks),
        research=snapshot["date"],
        generation=provider(),
    )


@app.get("/api/quotes")
def quotes():
    return feeds.get()


@app.get("/api/overview")
def overview():
    return dict(
        stocks=listings,
        indices=snapshot["indices"],
        date=snapshot["date"],
        report=snapshot["report"],
        sentiment=counts,
        feed=feeds.get(),
        engine=provider(),
        built=snapshot["built"],
    )


@app.get("/api/stocks")
def listing(sector: str | None = None, minimum: float = 0, q: str = ""):
    return [
        s
        for s in listings
        if (not sector or s["sector"] == sector)
        and s["score"] >= minimum
        and q.casefold() in (s["symbol"] + " " + s["name"]).casefold()
    ]


def lookup(symbol):
    if symbol.upper() not in stocks:
        raise HTTPException(404, "Symbol outside coverage")
    return stocks[symbol.upper()]


@app.get("/api/stocks/{symbol}")
def detail(symbol: str):
    s = lookup(symbol)
    sym = s["symbol"]
    feeds.subscribe(sym)
    return {
        **s,
        "news": [n for n in stories if sym in n["symbols"]][:25],
        "financial": financial.get(sym),
        "forecast": forecasts[sym],
        "ohlcv": bars[sym]
        + [
            b
            for d, b in sorted(feeds.history.get(sym, {}).items())
            if d > snapshot["date"]
        ],
        "liveQuote": feeds.tick.get(sym),
    }


@app.get("/api/compare")
def compare(symbols: str, sessions: int = 63):
    """Compare two to four comma-separated NSE symbols on common sessions."""
    return comparison(symbols, sessions, snapshot, stocks, bars)


@app.get("/api/news")
def news(symbol: str | None = None, tone: int | None = None):
    return [
        n
        for n in stories
        if (not symbol or symbol.upper() in n["symbols"])
        and (tone is None or n.get("tone") == tone)
    ]


@app.get("/api/validation")
def models():
    return validation


@app.get("/api/portfolio")
def portfolio(uid=Depends(require)):
    with connect() as q:
        rows = ledger(q, uid)
    return account_view(rows, stocks, bars, snapshot["indices"], feeds.tick)


@app.get("/api/reports/{symbol}")
def pdf(symbol: str):
    s = lookup(symbol)
    code = s["symbol"]
    return Response(
        brief(
            s, snapshot["date"], forecasts[code], validation, financial.get(code, {})
        ),
        media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="{code}-Bharat-Value.pdf"'
        },
    )


class Assumptions(BaseModel):
    cash: float = Field(gt=0, lt=1e10)
    shares: float = Field(gt=0, lt=1e10)
    growth: float = Field(ge=-60, le=80)
    discount: float = Field(gt=0, le=60)
    terminal: float = Field(ge=-10, le=30)
    net_debt: float = Field(default=0, ge=-1e10, le=1e10)


@app.post("/api/dcf")
def scenario(body: Assumptions):
    try:
        return {
            k: dcf(**{**body.model_dump(), "growth": body.growth + offset})
            for k, offset in [("Bear", -4), ("Base", 0), ("Bull", 4)]
        }
    except ValueError as exc:
        raise HTTPException(422, str(exc))


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=500)
    symbol: str | None = Field(default=None, max_length=24)
    history: list[str] = Field(default_factory=list, max_length=6)


generation_gate = threading.BoundedSemaphore(2)


@app.post("/api/ask")
def ask(body: Question):
    if not generation_gate.acquire(blocking=False):
        raise HTTPException(429, "Two research requests are active. Try again shortly.")
    try:
        return assistant.query(
            body.question, body.symbol, [h[:500] for h in body.history]
        )
    finally:
        generation_gate.release()


@app.get("/download", include_in_schema=False)
def project():
    out = BytesIO()
    with ZipFile(out, "w", ZIP_DEFLATED, compresslevel=3) as z:
        names = [
            "README.md",
            "schema.sql",
            "requirements.txt",
            "training.txt",
            "Dockerfile",
            "compose.yaml",
            ".dockerignore",
            ".env.example",
            ".gitignore",
            "ai.txt",
            "dev.txt",
        ]
        files = [*BASE.glob("*.py"), *(BASE / n for n in names)]
        for folder in ["data", "static", "docs", "tests"]:
            files.extend(
                p
                for p in (BASE / folder).rglob("*")
                if p.suffix
                in {
                    ".md",
                    ".json",
                    ".gz",
                    ".csv",
                    ".svg",
                    ".css",
                    ".js",
                    ".html",
                    ".txt",
                    ".woff2",
                    ".png",
                    ".webp",
                    ".py",
                    ".sql",
                    ".mmd",
                }
            )
        for p in files:
            if p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(BASE):
                z.write(p, "bharat-value-ai/" + str(p.relative_to(BASE)))
    return Response(
        out.getvalue(),
        media_type="application/zip",
        headers={"Content-Disposition": 'attachment; filename="Bharat-Value-AI.zip"'},
    )
