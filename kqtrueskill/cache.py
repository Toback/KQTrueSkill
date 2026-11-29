"""Disk cache for the game loaders, so the scripts of one refresh don't each redo lineup inference.

A cached result is reused only while the kqtrueskill sources and every file under inputs() are
unchanged: same contents for small files under data/ and results/ (refresh steps rewrite some of
them with the same contents, e.g. data/legacy_queens.csv), same size and mtime for the rest. A loader that starts
reading a file outside inputs() must add it there. Only calls without arguments, or with bool keyword arguments, are cached.
Delete results/cache to clear it; scripts/refresh_all.sh starts each data prep with an empty one,
and the fit and report stages reuse what prep cached.
"""

from __future__ import annotations

import functools
import hashlib
import os
import pickle
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CACHE_DIR = ROOT / "results/cache"


def inputs() -> list[Path]:
    """Every file or directory the cached loaders read."""
    from .data import DEFAULT_DATA_DIR
    from .tournament import DEFAULT_SHEETS_DIR
    return [
        DEFAULT_DATA_DIR / "game.csv",
        DEFAULT_DATA_DIR / "usergame.csv",
        DEFAULT_SHEETS_DIR,
        ROOT / "data",  # includes the API supplement (data/hivemind_api) and the slim snapshot (data/hivemind_slim)
        ROOT / "old",
        ROOT / "results/legacy_links.csv",
        ROOT / "results/seat_roles.parquet",
    ]


def _files(path: Path):
    if path.is_file():
        yield str(path)
    for d, dirs, files in os.walk(path):
        dirs[:] = sorted(x for x in dirs if x not in (".git", "__pycache__"))
        yield from (os.path.join(d, f) for f in sorted(files))


def fingerprint() -> str:
    from .corpus import CORPUS, use_corpus
    from .data import DEFAULT_DATA_DIR, slim_mode
    # data/corpus is written from the loaders' output (the end of data prep); it is an input
    # only when the loaders read it instead of the HiveMind export
    skip = "" if use_corpus(DEFAULT_DATA_DIR) else str(CORPUS) + os.sep
    h = hashlib.sha256(b"slim" if slim_mode() else b"full")  # fast mode reads other files (kqtrueskill/hivemind.py)
    for f in sorted(Path(__file__).parent.glob("*.py")):
        h.update(f.read_bytes())
    for root in inputs():
        rewritten = root.is_relative_to(ROOT / "data") or root.is_relative_to(ROOT / "results")
        for f in _files(root):
            if skip and f.startswith(skip):
                continue
            st = os.stat(f)
            if rewritten and st.st_size < 1 << 20:
                h.update(f"{f}\0".encode() + open(f, "rb").read())
            else:
                h.update(f"{f}\0{st.st_size}\0{st.st_mtime_ns}\n".encode())
    return h.hexdigest()[:20]


def disk_cached(fn):
    """Cache fn's result in CACHE_DIR, keyed on its name, its bool keyword arguments and fingerprint()."""
    @functools.wraps(fn)
    def wrapper(*args, **kwargs):
        if args or not all(isinstance(v, bool) for v in kwargs.values()):
            return fn(*args, **kwargs)
        kw = "".join(f"-{k}={v}" for k, v in sorted(kwargs.items()))
        path = CACHE_DIR / f"{fn.__module__}.{fn.__qualname__}{kw}-{fingerprint()}.pkl"
        if path.exists():
            with open(path, "rb") as f:
                return pickle.load(f)
        out = fn(**kwargs)
        CACHE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(f".{os.getpid()}.tmp")
        with open(tmp, "wb") as f:
            pickle.dump(out, f, protocol=pickle.HIGHEST_PROTOCOL)
        os.replace(tmp, path)
        return out
    return wrapper
