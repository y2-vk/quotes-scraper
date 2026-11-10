"""HTTP fetching with retries, backoff and a robots.txt check."""

from __future__ import annotations

import logging
import random
import time
from typing import Callable, Optional
from urllib.parse import urljoin, urlparse
from urllib.robotparser import RobotFileParser

import requests

log = logging.getLogger(__name__)

#: Status codes worth another go. Everything else is a hard failure.
RETRY_STATUSES = {408, 425, 429, 500, 502, 503, 504}


class FetchError(RuntimeError):
    """Raised when a URL could not be fetched after every retry."""

    def __init__(self, url: str, attempts: int, reason: str) -> None:
        super().__init__(f"{url} failed after {attempts} attempt(s): {reason}")
        self.url = url
        self.attempts = attempts
        self.reason = reason


class RobotsDisallowed(PermissionError):
    """Raised when robots.txt forbids fetching a URL."""

    def __init__(self, url: str) -> None:
        super().__init__(f"robots.txt disallows {url}")
        self.url = url


class Fetcher:
    """A tiny requests wrapper with retries and a politeness delay.

    The delay between successful requests and the backoff between retries are
    both configurable, and ``sleep`` is injectable so tests do not actually
    wait.
    """

    def __init__(
        self,
        *,
        retries: int = 4,
        backoff: float = 0.8,
        max_backoff: float = 30.0,
        delay: float = 1.0,
        timeout: float = 15.0,
        user_agent: str = "quotecrawl/1.0 (+https://github.com/7husein-hup)",
        session: Optional[requests.Session] = None,
        sleep: Callable[[float], None] = time.sleep,
        jitter: bool = True,
    ) -> None:
        self.retries = retries
        self.backoff = backoff
        self.max_backoff = max_backoff
        self.delay = delay
        self.timeout = timeout
        self.sleep = sleep
        self.jitter = jitter
        self.session = session or requests.Session()
        self.session.headers.update({"User-Agent": user_agent})
        self._last_request_at: Optional[float] = None
        self._robots: dict[str, RobotFileParser] = {}
        self.requests_made = 0

    # -- politeness -----------------------------------------------------
    def _wait(self) -> None:
        if self._last_request_at is None or self.delay <= 0:
            return
        elapsed = time.monotonic() - self._last_request_at
        remaining = self.delay - elapsed
        if remaining > 0:
            self.sleep(remaining)

    def _backoff_seconds(self, attempt: int, retry_after: Optional[str] = None) -> float:
        if retry_after:
            try:
                return min(float(retry_after), self.max_backoff)
            except ValueError:
                pass
        seconds = self.backoff * (2 ** (attempt - 1))
        if self.jitter:
            seconds *= random.uniform(0.75, 1.25)
        return min(seconds, self.max_backoff)

    # -- robots ---------------------------------------------------------
    def robots_allows(self, url: str) -> bool:
        """Check robots.txt once per host and cache the answer."""
        parts = urlparse(url)
        host = f"{parts.scheme}://{parts.netloc}"
        if host not in self._robots:
            parser = RobotFileParser()
            parser.set_url(urljoin(host, "/robots.txt"))
            try:
                response = self.session.get(parser.url, timeout=self.timeout)
                parser.parse(response.text.splitlines() if response.ok else [])
            except requests.RequestException:
                # No robots.txt reachable: treat as unrestricted, which is
                # what RFC 9309 says to do for a 4xx.
                parser.parse([])
            self._robots[host] = parser
        return self._robots[host].can_fetch(self.session.headers["User-Agent"], url)

    # -- fetching -------------------------------------------------------
    def get(self, url: str) -> str:
        """Fetch *url* and return the body, retrying transient failures."""
        if not self.robots_allows(url):
            raise RobotsDisallowed(url)

        last_reason = "no attempt made"
        for attempt in range(1, self.retries + 1):
            self._wait()
            try:
                response = self.session.get(url, timeout=self.timeout)
                self._last_request_at = time.monotonic()
                self.requests_made += 1

                if response.status_code in RETRY_STATUSES:
                    last_reason = f"HTTP {response.status_code}"
                    wait = self._backoff_seconds(attempt, response.headers.get("Retry-After"))
                    log.warning(
                        "attempt %d/%d for %s got %s, retrying in %.1fs",
                        attempt, self.retries, url, response.status_code, wait,
                    )
                    if attempt < self.retries:
                        self.sleep(wait)
                    continue

                if response.status_code >= 400:
                    # 4xx other than the retryable ones is a real answer: the
                    # page is gone or we are not allowed, so retrying is pointless.
                    raise FetchError(url, attempt, f"HTTP {response.status_code}")
                return response.text

            except requests.RequestException as exc:
                last_reason = f"{type(exc).__name__}: {exc}"
                wait = self._backoff_seconds(attempt)
                log.warning(
                    "attempt %d/%d for %s raised %s, retrying in %.1fs",
                    attempt, self.retries, url, type(exc).__name__, wait,
                )
                if attempt < self.retries:
                    self.sleep(wait)

        raise FetchError(url, self.retries, last_reason)
