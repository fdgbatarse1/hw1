## Threaded Orders Client

Fetches `/item/{item_id}` from the mock server concurrently and writes a CSV.

### Run

```bash
uv run python client_threads.py --total 1000 --workers 10 --attempts 5 --timeout 5.0 --output items_threads.csv
```

Key flags:

- `--total`: how many IDs to fetch starting from 1
- `--workers`: thread pool size
- `--attempts`: max attempts per ID
- `--timeout`: request timeout seconds

### Behavior

- Respects server limit (20 rps) by capping at 18 rps via local limiter
- Retries on 429 using `Retry-After` and on 5xx with 1s backoff
- Aborts on non-retryable 4xx
- Writes a flat CSV of core order fields
