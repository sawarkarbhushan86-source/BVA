# Storage and ownership

[Executable SQL](../schema.sql) initialises the same four tables on SQLite or PostgreSQL when FastAPI starts. The database holds private account data. Market and model files are shared read-only inputs during a server run.

```mermaid
erDiagram
    users ||--o{ sessions : owns
    users ||--|| preferences : saves
    users ||--o{ trades : records
    users {
        text id PK
        text username UK
        text password_hash
        bigint created_at
    }
    sessions {
        text token_hash PK
        text user_id FK
        bigint expires
    }
    preferences {
        text user_id PK,FK
        text watchlist
        text screens
    }
    trades {
        text id PK
        text user_id FK
        text ticker
        text trade_date
        text side
        bigint quantity
        bigint price_paise
        bigint fees_paise
        bigint created_at
    }
```

- Usernames are case-folded. Passwords are salted and hashed with scrypt. A random session credential travels in an HttpOnly, SameSite=Strict cookie. Only its digest and seven-day expiry are stored. User creation and expiry use Unix seconds.
- Each account gets one preferences row containing a JSON array of symbols and a JSON map of saved filters. The API validates symbols, filter shapes and payload limits. Guest preferences live in local browser storage.
- A trade carries an ISO trading date, BUY or SELL side, positive integer quantity and unit price, and nonnegative total fees. Money is stored in paise. Same-date trades sort by creation time in nanoseconds and ID. The server derives the owner from the session. Each write locks the account on PostgreSQL or obtains an immediate SQLite transaction, checks the complete FIFO history, and rolls back oversells. Holdings and P&L are recomputed from the ledger. No separate cash or tax ledger exists.
- Owner foreign keys cascade on deletion. Session expiry and per-user chronological trade lookups have indexes. The API limits one account to 5,000 trades. Schema creation is idempotent. An existing installation needs explicit migration scripts for later schema changes.

## Shared data contracts

| File | Meaning |
|---|---|
| `data/nifty500.csv` | Company, industry, NSE symbol, series and ISIN. The earlier 100-name mapping remains in `universe.csv` and `sources.json` for reference. |
| `research.json` | Price date, build time, dated indices, stocks, rankings, metric dictionaries, flags, histories and linked news. |
| `ohlcv.json.gz` | Per symbol, rows containing session date, open, high, low, close, share volume and adjusted close. A raw-history flag identifies an exchange-only fallback. |
| `statements.json.gz` | Annual, quarter, balance and ownership records keyed by period, document metadata and source retrieval times. |
| `actions.json` | Dated researched adjustments to the previous close with factor, reason and filing URL. |
| `forecasts.json` | Per-symbol horizon estimates, residual ranges, model margins, base values, missing features and TreeSHAP effects. |
| `validation.json` | Fold boundaries and metrics, model comparisons, historical coverage, trading assumptions and curves. |
| `passages.json.gz` | Passage ID mapped to company, document type, period, known publication date, URL, PDF page and text. |

The optional raw cache contains downloaded files, trading panels and inference results. Runtime state holds a separate timestamped quote and news cache. Neither directory is part of the downloadable project. Back up the database and sensitive configuration independently.

The comparison API reads the shared stock and bar records for the selected date. Symbols and window size travel in the URL. The endpoint does not read or write any user records.
