"""Command line entry point: python -m quotecrawl"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from .crawler import BASE_URL, crawl, write_csv
from .fetch import FetchError, Fetcher, RobotsDisallowed


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="quotecrawl",
        description="Scrape quotes.toscrape.com (a site built for scraping practice) into a CSV.",
    )
    parser.add_argument("-o", "--out", type=Path, default=Path("data/quotes.csv"), help="CSV to write")
    parser.add_argument("--start-url", default=BASE_URL, help="first page to fetch")
    parser.add_argument("--max-pages", type=int, default=10, help="stop after this many pages")
    parser.add_argument("--delay", type=float, default=1.0, help="seconds between requests")
    parser.add_argument("--retries", type=int, default=4, help="attempts per page before giving up")
    parser.add_argument("--timeout", type=float, default=15.0, help="per-request timeout in seconds")
    parser.add_argument("--on-error", choices=["stop", "skip"], default="stop", help="what to do when a page fails")
    parser.add_argument("-v", "--verbose", action="store_true", help="log every retry")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.WARNING,
        format="%(levelname)s %(message)s",
    )

    fetcher = Fetcher(retries=args.retries, delay=args.delay, timeout=args.timeout)
    try:
        quotes, stats = crawl(
            args.start_url,
            max_pages=args.max_pages,
            fetcher=fetcher,
            on_error=args.on_error,
        )
    except RobotsDisallowed as exc:
        print(f"refusing to crawl: {exc}", file=sys.stderr)
        return 2
    except FetchError as exc:
        print(f"giving up: {exc}", file=sys.stderr)
        return 1

    write_csv(quotes, args.out)
    print(f"{stats.summary()} -> {args.out}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
