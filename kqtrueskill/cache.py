"""On-disk cache for the loaded game streams, keyed by every input file's size and mtime.

scripts/refresh_all.sh runs a dozen scripts that each call load_games() and
load_tournament_games(). The first call parses the CSVs and infers lineups; later calls
with the same inputs and the same kqtrueskill source load a pickle instead.

The key covers the HiveMind CSVs and API supplement, the tournament-sheets files that
tournament.py reads, the hand-curated files under data/, and the package source.
Set KQ_CACHE=0 to bypass it. Entries live in results/.cache/.
"""

from __future__ import annotations

import hashlib
import os
import pickle
from pathlib import Path
from typing import Callable

CACHE_DIR = Path(__file__).resolve().parents[1] / "results" / ".cache"
PACKAGE_DIR = Path(__file__).resolve().parent


def enabled() -> bool:
    return os.environ.get("KQ_CACHE", "1") != "0"


def _stamp(paths) -> list:
    out = []
    for p in sorted({Path(p) for p in paths}):
        try:
            st = p.stat()
            out.append((str(p), st.st_size, st.st_mtime_ns))
        except FileNotFoundError:
            out.append((str(p), None, None))
    return out


def cached(tag: str, inputs: list[Path], compute: Callable[[], object], extra: object = None):
    """compute(), or its pickled result from an earlier call with unchanged inputs."""
    if not enabled():
        return compute()
    sources = list(PACKAGE_DIR.glob("*.py"))
    key = hashlib.sha256(repr((tag, _stamp(inputs), _stamp(sources), extra)).encode()).hexdigest()[:24]
    path = CACHE_DIR / f"{tag}-{key}.pkl"
    if path.exists():
        try:
            with open(path, "rb") as f:
                return pickle.load(f)
        except Exception:  # truncated or from an incompatible version: recompute
            pass
    value = compute()
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".tmp{os.getpid()}")
    with open(tmp, "wb") as f:
        pickle.dump(value, f, protocol=pickle.HIGHEST_PROTOCOL)
    os.replace(tmp, path)
    for old in CACHE_DIR.glob(f"{tag}-*.pkl"):  # keep only the current entry per tag
        if old != path:
            old.unlink(missing_ok=True)
    return value
