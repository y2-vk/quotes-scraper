# quotecrawl

A paginated web scraper that is built to survive a bad day: it retries transient failures with exponential backoff, honours `Retry-After`, checks `robots.txt` before it fetches anything, waits between requests, and writes the results to CSV.

The target is [quotes.toscrape.com](https://quotes.toscrape.com), a site that exists specifically for people to practise scraping on. Nothing here points at a site whose terms forbid it.

## What it handles

- **Retries** on 408, 425, 429, 500, 502, 503 and 504, plus connection errors and timeouts, with exponential backoff and jitter. `Retry-After` from the server wins over the computed delay.
- **No pointless retries**: a 404 or 403 fails immediately instead of hammering the server four times.
- **robots.txt** is fetched once per host and cached; a disallowed path raises before the request is made.
- **Politeness**: a configurable delay between requests, and a User-Agent that says who is calling.
- **Per-page failure policy**: `--on-error stop` gives up, `--on-error skip` records the failure and keeps the pages it already has.
- **CSV output** with a header row: `quote,author,tags`.

## Requirements

Python 3.9+, `requests`, `beautifulsoup4`.

```bash
pip install -r requirements.txt
```

## Usage

```bash
python -m quotecrawl -o data/quotes.csv --max-pages 5 --delay 0.7
```

| Flag | Default | What it does |
| --- | --- | --- |
| `-o, --out` | `data/quotes.csv` | Where the CSV goes |
| `--start-url` | `https://quotes.toscrape.com` | First page |
| `--max-pages` | `10` | Page budget |
| `--delay` | `1.0` | Seconds between requests |
| `--retries` | `4` | Attempts per page |
| `--timeout` | `15.0` | Per-request timeout |
| `--on-error` | `stop` | `stop` or `skip` when a page fails |
| `-v, --verbose` | off | Log every retry attempt |

## Sample output

```
$ python -m quotecrawl -o data/quotes.csv --max-pages 5 --delay 0.7
  page 1: 10 quotes <- https://quotes.toscrape.com
  page 2: 10 quotes <- https://quotes.toscrape.com/page/2/
  page 3: 10 quotes <- https://quotes.toscrape.com/page/3/
  page 4: 10 quotes <- https://quotes.toscrape.com/page/4/
  page 5: 10 quotes <- https://quotes.toscrape.com/page/5/
5 page(s), 50 quote(s) -> data/quotes.csv
```

The first lines of `data/quotes.csv` (committed, so you can look without running anything):

```
quote,author,tags
The world as we have created it is a process of our thinking. It cannot be changed without changing our thinking.,Albert Einstein,"change, deep-thoughts, thinking, world"
"It is our choices, Harry, that show what we truly are, far more than our abilities.",J.K. Rowling,"abilities, choices"
```

With retries visible (`-v`), a server that is struggling looks like this:

```
WARNING attempt 1/4 for https://example.test/page got 503, retrying in 2.0s
WARNING attempt 2/4 for https://example.test/page got 503, retrying in 1.6s
```

## Tests

```bash
python -m pytest
```

The retry tests run against a local `http.server` that fails on purpose: one endpoint 503s twice then succeeds, one always 503s, one 404s, one is blocked by a generated `robots.txt`. No real network needed, and the injected `sleep` records the delays instead of waiting for them.

```
$ python -m pytest
...........                                                              [100%]
11 passed in 2.67s
```

## Using it on another site

Change `--start-url` and the selectors in `quotecrawl/crawler.py::parse_quotes`. Check that site's `robots.txt` and terms first; the robots check will refuse the page for you if it is off limits.

## Licence

MIT. See [LICENSE](LICENSE).

---

Part of my portfolio: **[7ussein-hup.github.io](https://7ussein-hup.github.io)** · all projects and their code on [GitHub](https://github.com/7ussein-hup).
