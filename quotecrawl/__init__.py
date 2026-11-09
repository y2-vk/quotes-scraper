"""quotecrawl - a polite, retrying paginated scraper that exports to CSV."""

from .crawler import CrawlStats, Quote, crawl, parse_quotes
from .fetch import FetchError, Fetcher, RobotsDisallowed

__version__ = "1.0.0"
__all__ = [
    "CrawlStats",
    "FetchError",
    "Fetcher",
    "Quote",
    "RobotsDisallowed",
    "crawl",
    "parse_quotes",
]
