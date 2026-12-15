"""Polite HTTP fetching.

- Identifies itself with a clear User-Agent.
- Respects robots.txt (including Crawl-delay) unless explicitly disabled.
- Waits between requests to the same host.
- Supports local files with the `file:` prefix, used by the offline demo and tests.
"""

from __future__ import annotations

import threading
import time
import urllib.robotparser
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlparse

import requests

USER_AGENT = "price-matcher/0.1 (+https://github.com/mariablanco-coder/price-matcher)"


class NotAllowedByRobots(Exception):
    pass


class Fetcher:
    def __init__(self, delay: float = 2.0, respect_robots: bool = True, timeout: int = 20):
        self.delay = delay
        self.respect_robots = respect_robots
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update({"User-Agent": USER_AGENT, "Accept-Encoding": "gzip, deflate"})
        self._robots: dict[str, urllib.robotparser.RobotFileParser | None] = {}
        self._last_request: dict[str, float] = {}
        # One lock per host: requests to the same store never overlap, even when
        # several sources of that store run in parallel.
        self._host_locks: dict[str, threading.Lock] = defaultdict(threading.Lock)
        self._robots_lock = threading.Lock()

    # -- local files ---------------------------------------------------------
    @staticmethod
    def _is_local(url: str) -> bool:
        return url.startswith("file:")

    @staticmethod
    def _read_local(url: str) -> str | None:
        path = Path(url[len("file:"):])
        return path.read_text(encoding="utf-8") if path.exists() else None

    # -- robots.txt ----------------------------------------------------------
    def _robots_for(self, url: str) -> urllib.robotparser.RobotFileParser | None:
        parts = urlparse(url)
        host = f"{parts.scheme}://{parts.netloc}"
        with self._robots_lock:
            return self._load_robots(host)

    def _load_robots(self, host: str) -> urllib.robotparser.RobotFileParser | None:
        if host not in self._robots:
            rp = urllib.robotparser.RobotFileParser()
            try:
                r = self.session.get(f"{host}/robots.txt", timeout=self.timeout)
                rp.parse(r.text.splitlines() if r.status_code == 200 else [])
            except requests.RequestException:
                rp = None
            self._robots[host] = rp
        return self._robots[host]

    def _wait(self, url: str) -> None:
        host = urlparse(url).netloc
        delay = self.delay
        rp = self._robots_for(url) if self.respect_robots else None
        if rp is not None:
            crawl_delay = rp.crawl_delay(USER_AGENT)
            if crawl_delay:
                delay = max(delay, float(crawl_delay))
        elapsed = time.time() - self._last_request.get(host, 0)
        if elapsed < delay:
            time.sleep(delay - elapsed)
        self._last_request[host] = time.time()

    # -- public API ------------------------------------------------------------
    def get_text(self, url: str) -> str | None:
        """Page content, or None if it doesn't exist (404 / missing file)."""
        if self._is_local(url):
            return self._read_local(url)
        if self.respect_robots:
            rp = self._robots_for(url)
            if rp is not None and not rp.can_fetch(USER_AGENT, url):
                raise NotAllowedByRobots(f"robots.txt does not allow fetching {url}")
        with self._host_locks[urlparse(url).netloc]:
            self._wait(url)
            r = self.session.get(url, timeout=self.timeout)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return r.text
