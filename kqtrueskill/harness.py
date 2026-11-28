"""Progressive (predict-then-update) evaluation, tuning, and block-bootstrap comparison.

Games are split chronologically: [0, burn_in) warms ratings and is never scored;
[burn_in, tune_end) selects hyperparameters; [tune_end, 1] is the reported test
window. Ratings carry state continuously across all three.
"""

from __future__ import annotations

import itertools
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass

import numpy as np

from .data import Game
from .raters import RATERS

EPS = 1e-6


def run(rater, games: list[Game]) -> np.ndarray:
    """P(blue wins) for every game, each predicted before that game's update."""
    preds = np.empty(len(games))
    for i, g in enumerate(games):
        preds[i] = rater.predict(g)
        rater.update(g)
    return preds


def log_loss(p: np.ndarray, y: np.ndarray) -> np.ndarray:
    """Per-game log loss (nats)."""
    p = np.clip(p, EPS, 1 - EPS)
    return -(y * np.log(p) + (1 - y) * np.log(1 - p))


@dataclass(frozen=True)
class Split:
    burn_in: float = 0.2
    tune_end: float = 0.5

    def masks(self, n: int) -> tuple[np.ndarray, np.ndarray]:
        i = np.arange(n)
        tune = (i >= int(self.burn_in * n)) & (i < int(self.tune_end * n))
        return tune, i >= int(self.tune_end * n)


def expand_grid(grid: dict[str, list]) -> list[dict]:
    keys = list(grid)
    return [dict(zip(keys, vals)) for vals in itertools.product(*(grid[k] for k in keys))]


_GAMES: list[Game] = []


def _init(games: list[Game]) -> None:
    """Worker setup: one BLAS/OpenMP thread per process, since the pool already fills the cores."""
    global _GAMES, _LIMITS
    from threadpoolctl import threadpool_limits
    _LIMITS = threadpool_limits(1)
    _GAMES = games


def _run_config(args: tuple[str, dict]) -> np.ndarray:
    name, params = args
    return run(RATERS[name](**params), _GAMES)


def run_grid(name: str, grid: dict[str, list] | list[dict], games: list[Game],
             workers: int = 30) -> tuple[list[dict], np.ndarray]:
    """Progressive predictions for every config: (configs, preds of shape [configs, games]).

    `grid` is a dict of axes or an explicit list of configs. Raters the Rust extension
    implements run there (see fast.py) unless KQ_ENGINE=python.
    """
    configs = expand_grid(grid) if isinstance(grid, dict) else list(grid)
    from . import fast
    if fast.available(name):
        return configs, fast.run_configs(name, configs, games, workers)
    with ProcessPoolExecutor(min(workers, len(configs)), initializer=_init, initargs=(games,)) as ex:
        return configs, np.stack(list(ex.map(_run_config, [(name, c) for c in configs])))


def grid_search(name: str, grid: dict[str, list], games: list[Game], split: Split,
                workers: int = 30) -> tuple[dict, np.ndarray, list[tuple[dict, float]]]:
    """Best params by tune-window log loss; returns (params, all-game preds, all (params, tune LL))."""
    y = np.array([g.blue_won for g in games], float)
    tune, _ = split.masks(len(games))
    configs, all_preds = run_grid(name, grid, games, workers)
    scored = [(c, float(log_loss(p[tune], y[tune]).mean())) for c, p in zip(configs, all_preds)]
    best = int(np.argmin([s for _, s in scored]))
    return configs[best], all_preds[best], scored


def warm_mask(games: list[Game], min_prior: int) -> np.ndarray:
    """True where all ten (user, role) slots had at least `min_prior` earlier games in that role."""
    seen: Counter = Counter()
    out = np.empty(len(games), bool)
    for i, g in enumerate(games):
        ms = g.blue.members() + g.gold.members()
        out[i] = all(seen[m] >= min_prior for m in ms)
        seen.update(ms)
    return out


def block_bootstrap_diff(loss_a: np.ndarray, loss_b: np.ndarray, blocks: np.ndarray,
                         n_boot: int = 2000, seed: int = 0) -> tuple[float, float, float]:
    """Mean of (loss_a - loss_b) and a 95% CI, resampling whole blocks (sessions)."""
    rng = np.random.default_rng(seed)
    uniq, inv = np.unique(blocks, return_inverse=True)
    d = loss_a - loss_b
    sums = np.bincount(inv, d, len(uniq))
    counts = np.bincount(inv, minlength=len(uniq))
    draws = rng.integers(0, len(uniq), (n_boot, len(uniq)))
    boot = sums[draws].sum(1) / counts[draws].sum(1)
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return float(d.mean()), float(lo), float(hi)


def calibration_error(p: np.ndarray, y: np.ndarray, bins: int = 10) -> float:
    """Expected calibration error with equal-width bins on P(blue)."""
    idx = np.minimum((p * bins).astype(int), bins - 1)
    ece = 0.0
    for b in range(bins):
        m = idx == b
        if m.any():
            ece += m.mean() * abs(p[m].mean() - y[m].mean())
    return float(ece)
