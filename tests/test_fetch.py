"""Retry behaviour, tested against a local server that misbehaves on purpose."""

from __future__ import annotations

import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from quotecrawl.fetch import FetchError, Fetcher, RobotsDisallowed


class FlakyHandler(BaseHTTPRequestHandler):
    """Serves /ok, /flaky (fails twice then works) and /down (always 503)."""

    hits: dict[str, int] = {}
    robots = "User-agent: *\nDisallow: /private\n"
    payload = "<html><body>hello</body></html>"

    def log_message(self, *args):  # keep test output clean
        pass

    def do_GET(self):  # noqa: N802 (http.server naming)
        FlakyHandler.hits[self.path] = FlakyHandler.hits.get(self.path, 0) + 1
        count = FlakyHandler.hits[self.path]

        if self.path == "/robots.txt":
            body = FlakyHandler.robots.encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if self.path == "/private":
            self.send_error(403)
            return

        if self.path == "/flaky" and count < 3:
            self.send_response(503)
            self.send_header("Retry-After", "2")
            self.end_headers()
            return

        if self.path == "/down":
            self.send_response(503)
            self.end_headers()
            return

        if self.path == "/missing":
            self.send_error(404)
            return

        body = FlakyHandler.payload.encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


@pytest.fixture()
def server():
    FlakyHandler.hits = {}
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), FlakyHandler)
    thread = threading.Thread(target=httpd.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{httpd.server_port}"
    httpd.shutdown()
    httpd.server_close()


def make_fetcher(sleeps: list[float], **kwargs) -> Fetcher:
    kwargs.setdefault("retries", 4)
    kwargs.setdefault("delay", 0)
    return Fetcher(sleep=lambda seconds: sleeps.append(seconds), **kwargs)


def test_retries_until_success(server):
    sleeps: list[float] = []
    fetcher = make_fetcher(sleeps)

    body = fetcher.get(f"{server}/flaky")

    assert "hello" in body
    assert FlakyHandler.hits["/flaky"] == 3
    # Retry-After on a 503 wins over the exponential backoff.
    assert sleeps == [2.0, 2.0]


def test_gives_up_after_retries(server):
    sleeps: list[float] = []
    fetcher = make_fetcher(sleeps, retries=3)

    with pytest.raises(FetchError) as excinfo:
        fetcher.get(f"{server}/down")

    assert excinfo.value.attempts == 3
    assert "HTTP 503" in str(excinfo.value)
    assert FlakyHandler.hits["/down"] == 3
    # Two waits for three attempts, both backing off.
    assert len(sleeps) == 2
    assert sleeps[1] > sleeps[0]


def test_client_errors_are_not_retried(server):
    sleeps: list[float] = []
    fetcher = make_fetcher(sleeps)

    with pytest.raises(FetchError):
        fetcher.get(f"{server}/missing")

    assert FlakyHandler.hits["/missing"] == 1
    assert sleeps == []


def test_robots_txt_is_respected(server):
    fetcher = make_fetcher([])

    with pytest.raises(RobotsDisallowed):
        fetcher.get(f"{server}/private")

    # Never even asked for the page itself.
    assert "/private" not in FlakyHandler.hits


def test_politeness_delay_between_requests(server):
    sleeps: list[float] = []
    fetcher = make_fetcher(sleeps, delay=0.5)

    fetcher.get(f"{server}/ok")
    fetcher.get(f"{server}/ok")

    assert len(sleeps) == 1
    assert 0 < sleeps[0] <= 0.5
