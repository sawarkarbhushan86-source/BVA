"""Small isolated user store. SQLite for a single workstation or PostgreSQL for shared hosting."""

import hashlib
import hmac
import json
import os
import secrets
import sqlite3
import time
from collections import defaultdict, deque
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from pathlib import Path
from threading import Lock
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parent
DB = os.getenv("DATABASE_URL", "")
FILE = Path(os.getenv("SQLITE_PATH", ROOT / ".state/accounts.sqlite3"))
router = APIRouter(prefix="/api")
TTL = 7 * 86400
COOKIE = "bva_session"
attempts = defaultdict(deque)
gate = Lock()


@contextmanager
def connect():
    if DB:
        import psycopg
        from psycopg.rows import dict_row

        conn = psycopg.connect(DB, row_factory=dict_row, connect_timeout=5)
    else:
        FILE.parent.mkdir(exist_ok=True, parents=True)
        conn = sqlite3.connect(FILE, timeout=10)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("BEGIN IMMEDIATE")
    try:

        def query(sql, args=()):
            return conn.execute(sql.replace("?", "%s") if DB else sql, args)

        yield query
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init():
    with connect() as q:
        for stmt in (ROOT / "schema.sql").read_text().split(";"):
            if stmt.strip():
                q(stmt)
        q("DELETE FROM sessions WHERE expires<?", (int(time.time()),))


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def password(value, salt):
    return hashlib.scrypt(
        value.encode(),
        salt=bytes.fromhex(salt),
        n=32768,
        r=8,
        p=2,
        maxmem=96 * 1024 * 1024,
    ).hex()


def account(request: Request):
    cookie = request.cookies.get(COOKIE)
    if not cookie:
        return None
    with connect() as q:
        row = q(
            "SELECT users.id,username FROM users JOIN sessions ON users.id=sessions.user_id WHERE token_hash=? AND expires>?",
            (digest(cookie), int(time.time())),
        ).fetchone()
        return dict(row) if row else None


def require(request: Request):
    u = account(request)
    if not u:
        raise HTTPException(401, "Sign in to access this workspace")
    return u["id"]


class Credentials(BaseModel):
    username: str = Field(min_length=3, max_length=36, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=10, max_length=128)


class Prefs(BaseModel):
    watchlist: list[str] = Field(max_length=500)
    screens: dict[str, dict] = Field(max_length=40)


class Trade(BaseModel):
    ticker: str = Field(min_length=1, max_length=30)
    trade_date: date
    side: Literal["BUY", "SELL"]
    quantity: int = Field(gt=0, le=100000000)
    price: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    fees: Decimal = Field(default=Decimal(0), ge=0, max_digits=12, decimal_places=2)


@router.get("/account")
def profile(request: Request):
    user = account(request)
    if not user:
        return {"user": None}
    with connect() as q:
        r = q("SELECT * FROM preferences WHERE user_id=?", (user["id"],)).fetchone()
    return {
        "user": user["username"],
        "watchlist": json.loads(r["watchlist"]),
        "screens": json.loads(r["screens"]),
    }


@router.post("/auth/logout")
def logout(response: Response, request: Request):
    with connect() as q:
        q(
            "DELETE FROM sessions WHERE token_hash=?",
            (digest(request.cookies.get(COOKIE, "")),),
        )
    response.delete_cookie(COOKIE)
    return {"user": None}


@router.post("/auth/{action}")
def authenticate(
    action: Literal["login", "register"],
    body: Credentials,
    request: Request,
    response: Response,
):
    now = int(time.time())
    client = request.client.host if request.client else "local"
    with gate:
        queue = attempts[client]
        while queue and queue[0] < now - 60:
            queue.popleft()
        if len(queue) >= 15:
            raise HTTPException(429, "Try again in a minute.")
        queue.append(now)
    username = body.username.casefold()
    with connect() as q:
        row = q("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        if action == "register":
            if os.getenv("ALLOW_REGISTRATION", "true").lower() != "true":
                raise HTTPException(403, "Registration is disabled.")
            if row:
                raise HTTPException(409, "Username unavailable.")
            uid = secrets.token_hex(16)
            salt = secrets.token_hex(16)
            created = q(
                "INSERT INTO users VALUES(?,?,?,?) ON CONFLICT DO NOTHING",
                (uid, username, salt + ":" + password(body.password, salt), now),
            )
            if not created.rowcount:
                raise HTTPException(409, "Username unavailable.")
            q("INSERT INTO preferences(user_id) VALUES(?)", (uid,))
        else:
            salt, expected = row["password_hash"].split(":") if row else ("00" * 16, "")
            if not hmac.compare_digest(password(body.password, salt), expected):
                raise HTTPException(401, "Invalid username or password.")
            uid = row["id"]
        secret = secrets.token_urlsafe(32)
        q(
            "DELETE FROM sessions WHERE token_hash=? OR expires<?",
            (digest(request.cookies.get(COOKIE, "")), now),
        )
        q("INSERT INTO sessions VALUES(?,?,?)", (digest(secret), uid, now + TTL))
    secure = (
        request.url.scheme == "https"
        or request.headers.get("x-forwarded-proto") == "https"
        or os.getenv("SECURE_COOKIES") == "true"
    )
    response.set_cookie(
        COOKIE, secret, max_age=TTL, httponly=True, secure=secure, samesite="strict"
    )
    return {"user": username}


@router.put("/preferences")
def preferences(body: Prefs, request: Request, uid=Depends(require)):
    if (
        not set(body.watchlist) <= request.app.state.symbols
        or len(body.model_dump_json()) > 50000
    ):
        raise HTTPException(422, "Check filters or ticker list.")
    for name, spec in body.screens.items():
        try:
            criteria = json.loads(spec.get("criteria", "{}"))
            if not isinstance(criteria, dict) or not all(
                isinstance(pair, list)
                and len(pair) == 2
                and all(value is None or type(value) in (int, float) for value in pair)
                for pair in criteria.values()
            ):
                raise ValueError
            if "score" in spec and type(spec["score"]) not in (int, float):
                raise ValueError
        except (ValueError, TypeError):
            raise HTTPException(422, "Invalid screen values")
        if not 1 <= len(name) <= 50 or any(
            not isinstance(x, (str, int, float)) for x in spec.values()
        ):
            raise HTTPException(422, "Invalid screen")
    with connect() as q:
        q(
            "UPDATE preferences SET watchlist=?,screens=? WHERE user_id=?",
            (json.dumps(body.watchlist), json.dumps(body.screens), uid),
        )
    return {"saved": True}


def ledger(q, uid):
    return [
        dict(r)
        for r in q(
            "SELECT id,ticker,trade_date,side,quantity,price_paise,fees_paise FROM trades WHERE user_id=? ORDER BY trade_date,created_at,id",
            (uid,),
        ).fetchall()
    ]


@router.post("/trades")
def trade(body: Trade, request: Request, uid=Depends(require)):
    from portfolio import lots

    bars = request.app.state.bars
    if body.ticker not in bars or body.trade_date.isoformat() not in {
        r[0] for r in bars[body.ticker]
    }:
        raise HTTPException(
            422, "Use a trading session within the stock’s available chart history."
        )
    with connect() as q:
        if DB:
            q("SELECT id FROM users WHERE id=? FOR UPDATE", (uid,))
        q(
            "INSERT INTO trades VALUES(?,?,?,?,?,?,?,?,?)",
            (
                secrets.token_hex(16),
                uid,
                body.ticker,
                str(body.trade_date),
                body.side,
                body.quantity,
                int(body.price * 100),
                int(body.fees * 100),
                time.time_ns(),
            ),
        )
        rows = ledger(q, uid)
        if len(rows) > 5000:
            raise HTTPException(422, "Transaction limit reached.")
        lots(rows)
    return {"saved": True}
