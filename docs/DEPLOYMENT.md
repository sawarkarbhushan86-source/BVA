# Operations guide

## Choose a runtime

| Mode | Requirements | Behaviour |
|---|---|---|
| Local research | Python 3.12 and `requirements.txt` | SQLite, built-in snapshots and extractive evidence. No provider key required. |
| Local inference | Add `ai.txt` and verified model files | CPU Qwen for generation and selection, ONNX FinBERT for new items. |
| Gemini | Set `LLM_PROVIDER=gemini`, `GEMINI_API_KEY` and a supported `GEMINI_MODEL` | Sends the question and selected evidence to Google. Quotas, region, billing and privacy terms apply. |
| Wider intraday quotes | Current Upstox account token in `UPSTOX_ACCESS_TOKEN` | Polls broker quotes for mapped EQ instruments during open sessions. Account permissions, renewal and possible data charges apply. |
| PostgreSQL | Psycopg and a reachable PostgreSQL database or the supplied Compose file | Durable private tables. Keep one app process for the embedded worker. |
| Refit and ingestion | Add `training.txt`, raw provider access, free disk space and CPU time | Separate batch job. The dashboard does not need these training packages. |

Follow the [local quickstart](../README.md#start-locally). Copy `.env.example` once. The process environment overrides file settings. Run from the project directory so relative paths resolve correctly. Avoid committing `.env`, personal data, model weights and caches. Restart the server after changing settings.

## Local inference

The reference CPU path uses the quantised Qwen2.5-1.5B-Instruct Q4_K_M model through llama.cpp, with two CPU threads and a 3,072-token context. Install a C/C++ compiler and CMake if no suitable wheel exists. On Debian-based Linux install build-essential, cmake and libgomp1 first.

```sh
CC=gcc CXX=g++ CMAKE_BUILD_PARALLEL_LEVEL=2 CMAKE_ARGS="-DGGML_NATIVE=OFF -DLLAMA_CURL=OFF" python -m pip install -r ai.txt
python setup_models.py
python setup_models.py --check
```

The downloader checks SHA-256 digests before accepting weights. Use the defaults `BHARAT_CACHE=.cache`, `LLAMA_MODEL=.cache/models/qwen.gguf`, `FINBERT_DIR=.cache/models` and `LLM_PROVIDER=local`. Adjust all three paths together if changing the cache. For FinBERT alone, install `training.txt` and run `python setup_models.py --finbert-only`. If the model host changes files, verify provenance and review the new digest before accepting it.

Status at `/health` indicates the configured provider. The response to each question reports the engine actually used. The app falls back to attributed evidence when a model is missing, times out or returns an unusable answer. The model may select a calculated comparison or a verbatim document sentence. Single-company summaries have figure and wording checks, which cannot ensure factual correctness. Follow-up questions can reuse previously named companies. Conversation context is short and client-supplied. Avoid entering secrets.

### Add reports and call transcripts

Install `training.txt`. Put permitted machine-readable PDF files beside a local JSON manifest. Each row needs `symbol`, `file`, `url` (HTTPS), `title`, `period` and `kind`. Supported document types are `Annual report` and `Earnings call`. Include `published` as an ISO date only if verified. An example for a PDF downloaded separately is shown below.

```json
[{
  "symbol": "INFY",
  "file": "infosys-ar-26.pdf",
  "url": "https://www.infosys.com/investors/reports-filings/annual-report/annual/documents/infosys-ar-26.pdf",
  "title": "Infosys Integrated Annual Report",
  "kind": "Annual report",
  "period": "FY 2025–26"
}]
```

Run `python documents.py /path/to/manifest.json` and restart. The importer updates passages for matching URLs. PDF page numbers refer to the PDF viewer. Scans require OCR first. Review extraction and publication dates. The downloadable archive includes files under `data/`, so ingest only documents cleared for that use. Restrict access to `/download` if serving private or licensed material.

## PostgreSQL and Docker

The default SQLite database lives at `.state/accounts.sqlite3`. Override `SQLITE_PATH` for a separate local database. For a hosted database set `DATABASE_URL` to a PostgreSQL URI with appropriate TLS options such as `sslmode=verify-full` and configure a trusted root certificate. Use a dedicated role and database. Startup creates tables and indexes from [schema.sql](../schema.sql).

For the supplied Compose stack, use a fresh local copy of the example environment. Generate a new random password and place it in `POSTGRES_PASSWORD` in the private file. Use only alphanumeric characters so the URI requires no escaping. This example prints a random value locally.

```sh
python -c "import secrets; print(secrets.token_hex(24))"
docker compose config --quiet
docker compose up --build -d
docker compose ps
curl -fsS http://127.0.0.1:3000/health
docker compose logs --tail=50 app
```

The app listens on host loopback port 3000. Only the internal application connects to PostgreSQL 16. The web container runs as UID 10001. PostgreSQL, runtime state and cache use named volumes. Stop with `docker compose down` to retain data. Changing the password variable does not rotate a previously initialised database credential. Back up and test restoration before migrations.

The default Docker image installs runtime packages only. It supports extractive answers or a configured Gemini endpoint. Use the local installation above for CPU models, or add their build dependencies, packages and a read-only model mount to a separate image. The bundled research data is copied at image build time. Rebuild the image after updating it.

## Scheduled updates and recovery

- The server starts a background thread, runs one cycle at startup and waits `REFRESH_INTERVAL` seconds between cycles. Default 300, minimum 60, zero disables it and ignores runtime quotes. Visible pages poll the app once a minute. News ingestion runs approximately every 30 minutes. Keep only one worker. Multiple processes duplicate polling and can race on cache writes.
- Exchange status comes from NSE. Unknown status is displayed on failure or stale checks. Open-session index requests and entitled broker quotes are polled. Without a token, recently viewed stocks can receive delayed Yahoo quotes. The recent subscription list is limited to 15 symbols per cycle. NSE closes are used when available. No guaranteed tick delivery or order execution exists.
- A quote is checked for a positive finite price and plausible ordered timestamp. Closing bars use NSE session files. The app keeps the last accepted data with its timestamp. Newer quotes can coexist with earlier model dates. An app asleep for several sessions can miss intervening bars. Run a batch rebuild to close gaps.
- The daily research build is deliberately separate from quote polling. Use a staging copy, back up `data/`, then install `training.txt`. Confirm provider access and entitlements before a collection. Confirm the constituent file against the dated official list. If replacing constituents, reconcile renamed symbols, old holdings and delistings first. Review actions in `data/actions.json` against exchange disclosures.

```sh
python -m pip install -r training.txt
python setup_models.py --finbert-only
OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1 python refresh.py
python -m unittest -v
python tests/check_release.py
```

Use `dev.txt` for the full testing toolchain. The first collection can take considerable time and make thousands of requests. Respect quotas and do not override provider blocks. The downloader uses a raw cache under `BHARAT_CACHE`. With an already populated raw cache, `python refresh.py --offline` refits without new data requests. `--cached` skips price and statement collection but still requests news. `--skip-training` reuses precomputed results only if their date matches. The shipped derived data alone cannot reproduce training without acquiring the original market history.

Run after a completed exchange session. Each file is replaced by a temporary write and rename. A group of files is not transactional. Publish only the entire verified staging release, restart the service, then check `/health`, a stock, an index, a PDF and the dates. Keep the last verified release available for rollback. Do not mix files after a partial failure. Current coverage checks intentionally reject incomplete builds. A listing change or missing archive may require manual reconciliation.

## Laptop and Colab

The compact dashboard reads precomputed metrics and uses no GPU. Keep a single process and limit BLAS and training threads to two. Use a separate environment for expensive retraining. On free Colab, upload and unzip the project, change to its directory with `%cd`, run `%pip install -r training.txt`, then run the tests with `!python -m unittest -q`. Use a mounted, private persistent folder for `BHARAT_CACHE` when collecting data. Free sessions can stop and third-party endpoints may block datacentre addresses. Never place API keys in a shared notebook. Colab hosting and resource availability have not been validated.

## Hardening before shared use

Place the service behind a TLS reverse proxy. Preserve the expected host, set `PUBLIC_HOST` to the hostname only and `SECURE_COOKIES=true`. Disable open registration with `ALLOW_REGISTRATION=false` after provisioning. Restrict the API reference, source download and expensive endpoints. Enforce body limits, request throttling, trusted proxy headers and authentication at the edge. Session throttling in the app is per process. Add database migrations, backup and restore tests, monitoring, secret rotation, multi-factor authentication where appropriate and an independent security review. Secure logs and redact query strings at the proxy. Verify data, model, privacy and financial regulatory obligations before publishing.
