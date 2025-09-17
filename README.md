## Mock Orders API + Threaded Client

A small teaching project with:

- A FastAPI server that serves deterministic mock order data, rate-limited to 20 req/sec and with occasional 5xx responses to exercise retry logic.
- A Python threaded client that fetches many items concurrently, respects rate limits, retries transient errors, and writes results to CSV.

### Quickstart

1. Start the server

```bash
cd server
uv run orders_server
# Swagger UI: http://127.0.0.1:8000/docs
```

Alternative without uv script:

```bash
uv run uvicorn orders_server.main:app --reload --port 8000
```

2. Run the threaded client

```bash
cd ../client
uv run python client_threads.py --total 1000 --workers 10 --attempts 5 --timeout 5.0 --output items_threads.csv
```

### Components

- Server (`server/`)

  - Endpoints: `/`, `/healthz`, `/item/{item_id}`
  - Rate limit: 20 req/sec per client IP (returns 429 with `Retry-After`)
  - Random 5xx (~10%) and small latency to mimic flaky upstreams

- Client (`client/`)
  - Uses `ThreadPoolExecutor` with a local rate limiter (18 rps) to stay below server limit
  - Retries on 429 and 5xx with backoff; aborts on non-retryable 4xx
  - Outputs a flat CSV of key order fields

### Requirements

- Python 3.10+ (server requires 3.13+ in its `pyproject`, but running via `uv` handles this automatically)
- `uv` is recommended for running (`pipx install uv`), but any modern PEP 517 toolchain will work
