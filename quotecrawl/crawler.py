"""Parse quotes.toscrape.com pages and walk the pagination."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Iterator, List, Optional
from urllib.parse import urljoin

from bs4 import BeautifulSoup

from .fetch import Fetcher

BASE_URL = "https://quotes.toscrape.com"


@dataclass(frozen=True)
class Quote:
    text: str
    author: str
    tags: List[str] = field(default_factory=list)

    def as_row(self) -> dict:
        return {"quote": self.text, "author": self.author, "tags": ", ".join(self.tags)}


@dataclass
class CrawlStats:
    pages: int = 0
    quotes: int = 0
    failed_pages: List[str] = field(default_factory=list)

    def summary(self) -> str:
        line = f"{self.pages} page(s), {self.quotes} quote(s)"
        if self.failed_pages:
            line += f", {len(self.failed_pages)} page(s) failed"
        return line


def parse_quotes(html: str) -> List[Quote]:
    """Pull the quotes out of one page of markup."""
    soup = BeautifulSoup(html, "html.parser")
    quotes: List[Quote] = []
    for block in soup.select("div.quote"):
        text_el = block.select_one("span.text")
        author_el = block.select_one("small.author")
        if text_el is None or author_el is None:
            continue
        tags = [tag.get_text(strip=True) for tag in block.select("a.tag")]
        quotes.append(
            Quote(
                text=text_el.get_text(strip=True).strip("\u201c\u201d"),
                author=author_el.get_text(strip=True),
                tags=tags,
            )
        )
    return quotes


def next_page(html: str, current_url: str) -> Optional[str]:
    """Absolute URL of the next page, or None on the last page."""
    soup = BeautifulSoup(html, "html.parser")
    link = soup.select_one("li.next > a")
    if link is None or not link.get("href"):
        return None
    return urljoin(current_url, link["href"])


def crawl(
    start_url: str = BASE_URL,
    *,
    max_pages: int = 10,
    fetcher: Optional[Fetcher] = None,
    on_error: str = "stop",
) -> tuple[List[Quote], CrawlStats]:
    """Walk the paginated listing and collect quotes.

    ``on_error`` is ``"stop"`` to abort on the first failed page or
    ``"skip"`` to record it and carry on with the next one.
    """
    fetcher = fetcher or Fetcher()
    stats = CrawlStats()
    collected: List[Quote] = []
    url: Optional[str] = start_url

    while url and stats.pages < max_pages:
        try:
            html = fetcher.get(url)
        except Exception as exc:
            if on_error == "stop":
                raise
            stats.failed_pages.append(url)
            print(f"  ! {url} failed ({exc})")
            break
        stats.pages += 1
        page_quotes = parse_quotes(html)
        collected.extend(page_quotes)
        stats.quotes += len(page_quotes)
        print(f"  page {stats.pages}: {len(page_quotes)} quotes <- {url}")
        url = next_page(html, url)

    return collected, stats


def write_csv(quotes: Iterable[Quote], destination: Path) -> Path:
    """Write quotes to *destination* as UTF-8 CSV with a header row."""
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with destination.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=["quote", "author", "tags"])
        writer.writeheader()
        for quote in quotes:
            writer.writerow(quote.as_row())
    return destination
