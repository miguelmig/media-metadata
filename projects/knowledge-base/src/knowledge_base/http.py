"""A tiny JSON-over-HTTP client with an on-disk cache, so re-exports cost no requests."""

from __future__ import annotations

import hashlib
import json
import logging
import time
from collections import Counter
from pathlib import Path
from typing import Any

import httpx

# Wikimedia asks for a User-Agent with contact details and throttles anonymous ones harder:
# set KB_USER_AGENT, e.g. "my-kb/0.1 (https://example.org/me; me@example.org)".
DEFAULT_USER_AGENT = "knowledge-base/0.1 (content-metadata side project)"
MAX_RETRY_WAIT_S = 30.0
MIN_INTERVAL_S = 0.5  # between live requests: Wikidata rate-limits bursts
_RETRYABLE = {429, 500, 502, 503, 504}

log = logging.getLogger(__name__)


class CachedJsonClient:
    def __init__(
        self,
        cache_dir: Path | None,
        *,
        user_agent: str | None = None,
        timeout: float = 20.0,
        retries: int = 3,
        min_interval_s: float = MIN_INTERVAL_S,
    ) -> None:
        self.cache_dir = cache_dir
        self.retries = retries
        self.min_interval_s = min_interval_s
        self.stats: Counter[str] = Counter()  # cached, requests, retries, wait_s
        self._last_request = 0.0
        self._http = httpx.Client(
            timeout=timeout,
            headers={"User-Agent": user_agent or DEFAULT_USER_AGENT},
            follow_redirects=True,
        )
        if cache_dir:
            cache_dir.mkdir(parents=True, exist_ok=True)

    def get(self, url: str, params: dict[str, Any]) -> Any:
        """GET ``url`` with ``params`` and return the JSON body. Params named ``api_key`` are
        sent but left out of the cache key."""
        public = {k: v for k, v in sorted(params.items()) if k != "api_key"}
        key = hashlib.sha256(json.dumps([url, public], sort_keys=True).encode()).hexdigest()
        path = self.cache_dir / f"{key[:2]}/{key}.json" if self.cache_dir else None
        if path and path.exists():
            self.stats["cached"] += 1
            return json.loads(path.read_text(encoding="utf-8"))

        for attempt in range(self.retries):
            self.stats["requests"] += 1
            if (pause := self._last_request + self.min_interval_s - time.monotonic()) > 0:
                time.sleep(pause)
            self._last_request = time.monotonic()
            resp = self._http.get(url, params=params)
            if resp.status_code in _RETRYABLE and attempt + 1 < self.retries:
                wait = _retry_after(resp, default=2.0**attempt)
                log.warning("HTTP %s from %s, retrying in %.0fs", resp.status_code, url, wait)
                self.stats["retries"] += 1
                self.stats["wait_s"] += round(wait)
                time.sleep(wait)
                continue
            resp.raise_for_status()
            break
        data = resp.json()
        if path:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data), encoding="utf-8")
        return data

    def close(self) -> None:
        self._http.close()


def _retry_after(resp: httpx.Response, default: float) -> float:
    try:
        wait = float(resp.headers.get("Retry-After", default))
    except ValueError:  # an HTTP date: not worth parsing for a capped wait
        wait = default
    return min(max(wait, 0.0), MAX_RETRY_WAIT_S)
