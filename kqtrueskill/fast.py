"""Run rater grids in the Rust extension (rust/, module `kqrate`) when it is installed.

    pip install ./rust          # builds with maturin; needs a Rust toolchain

The extension runs every config of a grid in parallel threads over a flat encoding of
the game stream. Elo, WengLin and SideRate repeat the Python arithmetic in order, so
predictions match raters.py to ~1e-15. RollingLogistic solves the same regression as
scikit-learn to a tighter tolerance (differences ~1e-4 in P, from sklearn's own tol).

Set KQ_ENGINE=python to force the pure-Python raters.
"""

from __future__ import annotations

import os

import numpy as np

from .data import Game

try:
    import kqrate
except ImportError:  # extension not built
    kqrate = None

# config keys in the column order lib.rs reads, with defaults from raters.py
PARAMS = {
    "SideRate": [("prior", 10.0), ("per_map", False), ("map_prior", 50.0)],
    "Elo": [("k_drone", 0.05), ("k_queen", 0.1), ("k_side", 0.01), ("split_roles", True)],
    "WengLin": [("sigma0", 1.0), ("sigma0_queen", None), ("tau", 0.01), ("tau_day", 0.0),
                ("queen_weight", 1.0), ("k_side", 0.01), ("split_roles", True)],
    "RollingLogistic": [("C", 1.0), ("queen_scale", 1.0), ("halflife_days", float("inf")), ("refit_every", 10)],
}


def available(name: str) -> bool:
    return kqrate is not None and name in PARAMS and os.environ.get("KQ_ENGINE", "rust") != "python"


class Encoded:
    """The game stream as flat arrays: seat keys (split by role, and per user), map, day, outcome."""

    def __init__(self, games: list[Game]):
        n = len(games)
        split: dict = {}
        anyk: dict = {}
        maps: dict = {}
        ks = np.empty(n * 10, np.int64)
        ka = np.empty(n * 10, np.int64)
        mp = np.empty(n, np.int64)
        day = np.empty(n)
        y = np.empty(n)
        j = 0
        for i, g in enumerate(games):
            for team in (g.blue, g.gold):
                for m in team.members():
                    ks[j] = split.setdefault(m, len(split))
                    ka[j] = anyk.setdefault(m[0], len(anyk))
                    j += 1
            mp[i] = maps.setdefault(g.map, len(maps))
            day[i] = g.start.timestamp() / 86400.0
            y[i] = float(g.blue_won)
        self.args = (ks, ka, len(split), len(anyk), mp, len(maps), day, y)
        self.n = n


_CACHE: dict[int, tuple[list[Game], Encoded]] = {}


def encode(games: list[Game]) -> Encoded:
    """Encoding of `games`, cached while the same list object is alive and unchanged in length."""
    hit = _CACHE.get(id(games))
    if hit is not None and hit[0] is games and hit[1].n == len(games):
        return hit[1]
    enc = Encoded(games)
    _CACHE.clear()  # keep one stream; streams are large
    _CACHE[id(games)] = (games, enc)
    return enc


def config_matrix(name: str, configs: list[dict]) -> np.ndarray:
    spec = PARAMS[name]
    rows = []
    for c in configs:
        unknown = set(c) - {k for k, _ in spec}
        if unknown:
            raise ValueError(f"{name}: no Rust support for params {unknown}")
        row = []
        for k, default in spec:
            v = c.get(k, default)
            if k == "sigma0_queen" and v is None:
                v = c.get("sigma0", 1.0)
            row.append(float(v))
        rows.append(row)
    return np.array(rows, float).reshape(len(configs), len(spec))


def run_configs(name: str, configs: list[dict], games: list[Game], workers: int | None = None) -> np.ndarray:
    """Predictions of shape [configs, games]; threads default to all cores (RAYON_NUM_THREADS)."""
    if workers and "RAYON_NUM_THREADS" not in os.environ:
        # read once, at the thread pool's first use
        os.environ["RAYON_NUM_THREADS"] = str(min(workers, os.cpu_count() or workers))
    if not games:
        return np.empty((len(configs), 0))
    return kqrate.run_configs(name, config_matrix(name, configs), *encode(games).args)
