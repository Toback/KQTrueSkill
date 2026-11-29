"""Read-once, rate-limited cache for KQ web sources (HiveMind API, Challonge).

Same layout and semantics as kq_tournament_sheets/scripts/kqcache.py (and
kq_stream_highlights/hivemind_scraper.py): <sheets>/cache/<source>/<category>/<key>.json
holds the parsed response, so every project reads the same files.

Every network read goes through `Cache.read_url`, and every cached value through `Cache.get`:
- `get` returns the cached file when one exists (unless `force`),
- each host gets at most one request per MIN_INTERVAL seconds,
- HTTP failures are cached too (as {"_error": ..., "_status": ...}), so a dead link is not
  asked for again; network trouble (timeouts, DNS) is not, so it is retried next run,
- each write appends {path, url, status, fetched_at} to cache/index.jsonl, which records when
  each file was fetched (the latest line for a path wins).

The HTTP layer is `opener(url, headers) -> bytes` (raising urllib.error.HTTPError/URLError),
so tests can pass a fake one.
"""

from __future__ import annotations

import json
import os
import time
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlparse

UA = "Mozilla/5.0 (compatible; KQTrueSkill-fetch/1.0; Killer Queen ratings research)"
MIN_INTERVAL = {"kqhivemind.com": 0.5, "challonge.com": 3.0}
DEFAULT_INTERVAL = 2.0

Opener = Callable[[str, dict], bytes]


def urlopen(url: str, headers: dict) -> bytes:
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=60) as resp:
        return resp.read()


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def write_atomic(path: Path, text: str) -> None:
    """Write `text` to `path` through a temporary file, so a crash never leaves half a file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text)
    os.replace(tmp, path)


def host_key(url: str) -> str:
    host = urlparse(url).hostname or ""
    for h in MIN_INTERVAL:
        if host == h or host.endswith("." + h):
            return h
    return host


class Cache:
    def __init__(self, sheets_dir: Path, opener: Opener = urlopen,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic):
        self.root = Path(sheets_dir)
        self.dir = self.root / "cache"
        self.index_path = self.dir / "index.jsonl"
        self.opener, self.sleep, self.clock = opener, sleep, clock
        self.requests: Counter[str] = Counter()  # network reads per host this run
        self._last: dict[str, float] = {}
        self._index: dict[str, dict] | None = None

    # -- the network ------------------------------------------------------------------------
    def _throttle(self, url: str) -> None:
        host = host_key(url)
        wait = MIN_INTERVAL.get(host, DEFAULT_INTERVAL) - (self.clock() - self._last.get(host, -1e9))
        if wait > 0:
            self.sleep(wait)
        self._last[host] = self.clock()

    def read_url(self, url: str, accept: str = "application/json") -> bytes:
        """One throttled GET. Raises urllib.error.HTTPError / URLError."""
        self._throttle(url)
        self.requests[host_key(url)] += 1
        return self.opener(url, {"User-Agent": UA, "Accept": accept})

    def read_json(self, url: str) -> Any:
        return json.loads(self.read_url(url))

    # -- the index --------------------------------------------------------------------------
    def index(self) -> dict[str, dict]:
        """path (relative to cache/) -> latest index record."""
        if self._index is None:
            self._index = {}
            if self.index_path.exists():
                for line in self.index_path.read_text().splitlines():
                    if line.strip():
                        rec = json.loads(line)
                        self._index[rec["path"]] = rec
        return self._index

    def record(self, path: Path, url: str, status: int | str, fetched_at: str | None = None) -> None:
        rec = {"path": str(path.relative_to(self.dir)), "url": url, "status": status,
               "fetched_at": fetched_at or now_iso()}
        self.index_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.index_path, "a") as f:
            f.write(json.dumps(rec) + "\n")
        self.index()[rec["path"]] = rec

    def fetched_at(self, path: Path) -> datetime | None:
        rec = self.index().get(str(path.relative_to(self.dir)))
        return datetime.fromisoformat(rec["fetched_at"]) if rec else None

    # -- cached values ----------------------------------------------------------------------
    @staticmethod
    def load(path: Path) -> Any:
        """The cached value at `path`; None if missing or a cached failure."""
        if not path.exists():
            return None
        data = json.loads(path.read_text())
        return None if isinstance(data, dict) and "_error" in data else data

    def get(self, path: Path, url: str, fetch: Callable[[], Any], force: bool = False) -> Any:
        """Cached value at `path`, else `fetch()` (which does the network reads) saved there.

        Returns None for a cached or fresh failure. A forced refetch that fails on the network
        keeps the old file.
        """
        if path.exists() and not force:
            return self.load(path)
        try:
            data = fetch()
            status: int | str = 200
        except urllib.error.HTTPError as e:
            data, status = {"_error": str(e), "_status": e.code}, e.code
        except (urllib.error.URLError, ValueError, TimeoutError, OSError) as e:
            print(f"  not cached, will retry later: {url}: {e}", flush=True)
            return None
        write_atomic(path, json.dumps(data, indent=2))
        self.record(path, url, status)
        return None if status != 200 else data

    def paged(self, url: str) -> list:
        """Every result of a paginated HiveMind list, following `next` links."""
        out = []
        while url:
            data = self.read_json(url)
            out += data.get("results", [])
            nxt = data.get("next")
            url = nxt if not nxt or nxt.startswith("http") else "https://kqhivemind.com" + nxt
        return out
