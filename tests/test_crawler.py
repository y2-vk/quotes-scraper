"""Parsing, pagination and CSV output."""

from pathlib import Path

from quotecrawl.crawler import Quote, crawl, next_page, parse_quotes, write_csv

PAGE_ONE = """
<div class="quote">
  <span class="text">&ldquo;Simplicity is prerequisite for reliability.&rdquo;</span>
  <span>by <small class="author">Edsger W. Dijkstra</small></span>
  <div class="tags">
    <a class="tag">simplicity</a>
    <a class="tag">engineering</a>
  </div>
</div>
<div class="quote">
  <span class="text">&ldquo;Premature optimization is the root of all evil.&rdquo;</span>
  <span>by <small class="author">Donald Knuth</small></span>
  <div class="tags"><a class="tag">optimization</a></div>
</div>
<ul class="pager">
  <li class="next"><a href="/page/2/">Next</a></li>
</ul>
"""

PAGE_TWO = """
<div class="quote">
  <span class="text">&ldquo;Talk is cheap. Show me the code.&rdquo;</span>
  <span>by <small class="author">Linus Torvalds</small></span>
  <div class="tags"><a class="tag">code</a></div>
</div>
<ul class="pager"><li class="previous"><a href="/">Previous</a></li></ul>
"""


def test_parse_quotes_strips_smart_quotes_and_collects_tags():
    quotes = parse_quotes(PAGE_ONE)

    assert len(quotes) == 2
    assert quotes[0].author == "Edsger W. Dijkstra"
    assert quotes[0].text.startswith("Simplicity")
    assert quotes[0].text.endswith("reliability.")
    assert quotes[0].tags == ["simplicity", "engineering"]
    assert quotes[1].tags == ["optimization"]


def test_parse_quotes_ignores_broken_blocks():
    html = '<div class="quote"><span class="text">orphan</span></div>'
    assert parse_quotes(html) == []


def test_next_page_is_absolute_and_none_on_last_page():
    assert next_page(PAGE_ONE, "https://quotes.toscrape.com/") == "https://quotes.toscrape.com/page/2/"
    assert next_page(PAGE_TWO, "https://quotes.toscrape.com/page/2/") is None


class FakeFetcher:
    def __init__(self, pages: dict[str, str]):
        self.pages = pages
        self.requested: list[str] = []

    def get(self, url: str) -> str:
        self.requested.append(url)
        return self.pages[url]


def test_crawl_follows_pagination_and_counts():
    fetcher = FakeFetcher(
        {
            "https://quotes.toscrape.com/": PAGE_ONE,
            "https://quotes.toscrape.com/page/2/": PAGE_TWO,
        }
    )

    quotes, stats = crawl("https://quotes.toscrape.com/", max_pages=5, fetcher=fetcher)

    assert len(quotes) == 3
    assert stats.pages == 2
    assert stats.quotes == 3
    assert stats.failed_pages == []
    assert fetcher.requested[-1].endswith("/page/2/")


def test_crawl_stops_at_max_pages():
    fetcher = FakeFetcher({"https://quotes.toscrape.com/": PAGE_ONE})
    _, stats = crawl("https://quotes.toscrape.com/", max_pages=1, fetcher=fetcher)
    assert stats.pages == 1


def test_write_csv_roundtrip(tmp_path: Path):
    out = write_csv(
        [Quote("Talk is cheap.", "Linus Torvalds", ["code", "linux"])],
        tmp_path / "nested" / "quotes.csv",
    )

    text = out.read_text(encoding="utf-8").splitlines()
    assert text[0] == "quote,author,tags"
    assert text[1] == 'Talk is cheap.,Linus Torvalds,"code, linux"'
