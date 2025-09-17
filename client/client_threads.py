import argparse
import csv
import logging
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Dict, Iterable, List, Optional

import httpx
from ratelimit import limits, sleep_and_retry


BASE_URL = "http://127.0.0.1:8000"
ITEM_PATH_TEMPLATE = "/item/{item_id}"

# Keep under the server's 20 req/sec limit
RATE_LIMIT_CALLS_PER_PERIOD = 18
RATE_LIMIT_PERIOD_SECONDS = 1

DEFAULT_MAX_WORKERS = 10
DEFAULT_TOTAL_IDS = 1000
DEFAULT_OUTPUT_CSV = "items_threads.csv"
DEFAULT_MAX_ATTEMPTS = 5
DEFAULT_REQUEST_TIMEOUT_SECONDS = 5.0


logger = logging.getLogger("client_threads")


@sleep_and_retry
@limits(calls=RATE_LIMIT_CALLS_PER_PERIOD, period=RATE_LIMIT_PERIOD_SECONDS)
def limited_get(client: httpx.Client, url: str, timeout: float) -> httpx.Response:
    return client.get(url, timeout=timeout)


def fetch_order(
    client: httpx.Client,
    item_id: int,
    max_attempts: int,
    timeout: float,
) -> Optional[Dict[str, object]]:
    url = f"{BASE_URL}{ITEM_PATH_TEMPLATE.format(item_id=item_id)}"

    for attempt in range(1, max_attempts + 1):
        try:
            response = limited_get(client, url, timeout)

            if response.status_code == 200:
                data = response.json()
                # Extract only flat fields for CSV
                row = {
                    "order_id": data.get("order_id"),
                    "account_id": data.get("account_id"),
                    "company": data.get("company"),
                    "status": data.get("status"),
                    "currency": data.get("currency"),
                    "subtotal": data.get("subtotal"),
                    "tax": data.get("tax"),
                    "total": data.get("total"),
                    "created_at": data.get("created_at"),
                }
                return row

            if response.status_code == 429:
                retry_after = response.headers.get("Retry-After")
                sleep_secs = 1.0
                try:
                    if retry_after is not None:
                        sleep_secs = float(retry_after)
                except ValueError:
                    sleep_secs = 1.0
                logger.warning(
                    "id=%s attempt=%s HTTP 429 (rate limited). Sleeping %.2fs then retrying",
                    item_id,
                    attempt,
                    sleep_secs,
                )
                time.sleep(sleep_secs)
                continue

            if 500 <= response.status_code < 600:
                logger.warning(
                    "id=%s attempt=%s HTTP %s. Sleeping 1s then retrying",
                    item_id,
                    attempt,
                    response.status_code,
                )
                time.sleep(1.0)
                continue

            if 400 <= response.status_code < 500:
                # Non-retryable client error
                logger.error(
                    "id=%s attempt=%s HTTP %s (non-retryable). Aborting",
                    item_id,
                    attempt,
                    response.status_code,
                )
                return None

            # Unexpected status: brief backoff and retry
            logger.warning(
                "id=%s attempt=%s Unexpected status %s. Sleeping 1s then retrying",
                item_id,
                attempt,
                response.status_code,
            )
            time.sleep(1.0)

        except (httpx.TimeoutException, httpx.TransportError) as exc:
            logger.warning(
                "id=%s attempt=%s Transport error: %s. Sleeping 1s then retrying",
                item_id,
                attempt,
                exc,
            )
            time.sleep(1.0)
        except Exception as exc:  # safeguard against unexpected errors
            logger.warning(
                "id=%s attempt=%s Unexpected exception: %s. Sleeping 1s then retrying",
                item_id,
                attempt,
                exc,
            )
            time.sleep(1.0)

    logger.error("id=%s Final failure after %s attempts", item_id, max_attempts)
    return None


def write_csv(rows: Iterable[Dict[str, object]], output_path: str) -> None:
    fieldnames = [
        "order_id",
        "account_id",
        "company",
        "status",
        "currency",
        "subtotal",
        "tax",
        "total",
        "created_at",
    ]
    with open(output_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def run_threaded(
    total_ids: int,
    max_workers: int,
    max_attempts: int,
    timeout: float,
    output_csv: str,
) -> None:
    rows: List[Dict[str, object]] = []

    logger.info(
        "Starting threaded fetch: total_ids=%s workers=%s rate<=%srps attempts=%s timeout=%ss",
        total_ids,
        max_workers,
        RATE_LIMIT_CALLS_PER_PERIOD,
        max_attempts,
        timeout,
    )

    client = httpx.Client()

    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        future_to_id = {
            executor.submit(fetch_order, client, item_id, max_attempts, timeout): item_id
            for item_id in range(1, total_ids + 1)
        }

        for future in as_completed(future_to_id):
            item_id = future_to_id[future]
            try:
                row = future.result()
                if row is not None:
                    rows.append(row)
            except Exception as exc:
                logger.error("id=%s Unhandled future exception: %s", item_id, exc)

    client.close()

    # Sort by order_id to make CSV deterministic and easy to eyeball
    rows.sort(key=lambda r: int(r["order_id"]))
    write_csv(rows, output_csv)

    logger.info("Completed. Wrote %s rows to %s", len(rows), output_csv)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Threaded client for mock-orders API")
    parser.add_argument("--total", type=int, default=DEFAULT_TOTAL_IDS, help="Total IDs to fetch (default: 1000)")
    parser.add_argument("--workers", type=int, default=DEFAULT_MAX_WORKERS, help="Max worker threads (default: 10)")
    parser.add_argument("--attempts", type=int, default=DEFAULT_MAX_ATTEMPTS, help="Max attempts per ID (default: 5)")
    parser.add_argument("--timeout", type=float, default=DEFAULT_REQUEST_TIMEOUT_SECONDS, help="Request timeout seconds (default: 5.0)")
    parser.add_argument("--output", default=DEFAULT_OUTPUT_CSV, help="Output CSV path (default: items_threads.csv)")
    parser.add_argument("--log-level", default="INFO", help="Logging level (default: INFO)")
    return parser.parse_args()


def main() -> None:
    args = parse_args()

    logging.basicConfig(
        level=getattr(logging, args.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s - %(message)s",
        handlers=[logging.StreamHandler(sys.stdout)],
    )

    run_threaded(
        total_ids=args.total,
        max_workers=args.workers,
        max_attempts=args.attempts,
        timeout=args.timeout,
        output_csv=args.output,
    )


if __name__ == "__main__":
    main()


