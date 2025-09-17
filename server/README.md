## Orders Mock Server (FastAPI)

Rate-limited mock Orders API for client exercises.

### Run

```bash
uv run orders_server
# or
uv run uvicorn orders_server.main:app --reload --port 8000
```

Docs:

- Swagger UI: http://127.0.0.1:8000/docs
- ReDoc: http://127.0.0.1:8000/redoc

### Endpoints

- `/` → service metadata
- `/healthz` → health check
- `/item/{item_id}` → returns deterministic order by ID

### Limits & Faults

- 20 req/sec per client IP (429 with `Retry-After: 1` when exceeded)
- ~10% random 5xx to simulate flaky upstreams
- Small random latency (50–150ms)
