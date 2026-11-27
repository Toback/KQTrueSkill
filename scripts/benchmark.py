"""Tune each rater on the tune window and report progressive log loss on the test window.

    python scripts/benchmark.py                 # full grids, writes results/benchmark.md
    python scripts/benchmark.py --quick --limit 400   # smoke test
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import DEFAULT_DATA_DIR, load_games  # noqa: E402
from kqtrueskill.harness import (Split, block_bootstrap_diff, calibration_error,  # noqa: E402
                                 grid_search, log_loss, warm_mask)

INF = math.inf

# (label, rater class, grid). The first entry is the reference for paired differences.
FULL = [
    ("SideRate (global)", "SideRate", {"prior": [2, 10, 50], "per_map": [False]}),
    ("SideRate (per map)", "SideRate", {"prior": [10], "per_map": [True], "map_prior": [10, 50, 200]}),
    ("Elo, one rating per player", "Elo", {
        "k_drone": [0.02, 0.035, 0.05, 0.075, 0.1], "k_queen": [0.05, 0.1, 0.15, 0.2, 0.4],
        "k_side": [0.0, 0.01, 0.03], "split_roles": [False]}),
    ("Elo, queen/drone split", "Elo", {
        "k_drone": [0.02, 0.035, 0.05, 0.075, 0.1], "k_queen": [0.05, 0.1, 0.15, 0.2, 0.4],
        "k_side": [0.0, 0.01, 0.03], "split_roles": [True]}),
    ("Weng-Lin, one rating per player", "WengLin", {
        "sigma0": [0.25, 0.5, 1], "sigma0_queen": [0.25, 0.5, 1, 2], "tau": [0, 0.02, 0.05],
        "tau_day": [0, 0.01, 0.03], "queen_weight": [1, 2, 3, 4], "k_side": [0.0, 0.01],
        "split_roles": [False]}),
    ("Weng-Lin, queen/drone split", "WengLin", {
        "sigma0": [0.25, 0.5, 1], "sigma0_queen": [0.25, 0.5, 1, 2], "tau": [0, 0.02, 0.05],
        "tau_day": [0, 0.01, 0.03], "queen_weight": [1, 2, 3, 4], "k_side": [0.0, 0.01],
        "split_roles": [True]}),
    ("Rolling logistic, queen/drone split", "RollingLogistic", {
        "C": [0.01, 0.03, 0.1, 0.3], "queen_scale": [1, 1.5, 2, 3], "halflife_days": [INF, 365, 120],
        "refit_every": [10]}),
]


def quick(grids):
    """First value of every grid axis: one config per rater."""
    return [(label, name, {k: v[:1] for k, v in grid.items()}) for label, name, grid in grids]


def fmt_params(p: dict) -> str:
    return ", ".join(f"{k}={v}" for k, v in p.items() if k != "split_roles")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    ap.add_argument("--limit", type=int, help="use only the first N games (smoke test)")
    ap.add_argument("--quick", action="store_true", help="one config per rater")
    ap.add_argument("--min-prior", type=int, default=10, help="warm-slice threshold per (user, role)")
    ap.add_argument("--out", type=Path, default=Path("results/benchmark"))
    args = ap.parse_args()

    t0 = time.time()
    games = load_games(args.data_dir)[: args.limit]
    print(f"{len(games)} games, {games[0].start:%Y-%m-%d} to {games[-1].start:%Y-%m-%d} "
          f"(loaded in {time.time() - t0:.1f}s)", flush=True)
    split = Split()
    tune, test = split.masks(len(games))
    y = np.array([g.blue_won for g in games], float)
    blocks = np.array([g.session for g in games])
    warm = warm_mask(games, args.min_prior) & test

    results = []
    for label, name, grid in (quick(FULL) if args.quick else FULL):
        t1 = time.time()
        params, preds, scored = grid_search(name, grid, games, split)
        results.append((label, name, params, preds, len(scored)))
        print(f"  {label}: {len(scored)} configs in {time.time() - t1:.1f}s, "
              f"tune LL {min(s for _, s in scored):.4f}, best {fmt_params(params)}", flush=True)

    ref_loss = log_loss(results[0][3], y)
    lines = [
        "# Progressive log loss benchmark",
        "",
        f"Data: {len(games)} games with all 10 players logged in, "
        f"{games[0].start:%Y-%m-%d} to {games[-1].start:%Y-%m-%d}.",
        f"Split by time: burn-in {split.burn_in:.0%} (unscored), tune to {split.tune_end:.0%} "
        f"({tune.sum()} games), test the rest ({test.sum()} games, "
        f"{len(set(blocks[test]))} cabinet-day sessions).",
        f"Warm slice: test games where all 10 seats had at least {args.min_prior} earlier games "
        f"in that role ({warm.sum()} games).",
        f"Δ is test log loss minus `{results[0][0]}`, with a 95% bootstrap CI over sessions.",
        "",
        "| Rater | Configs | Tune LL | Test LL | Δ vs global side rate [95% CI] | Warm LL | Brier | Acc | ECE |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    summary = []
    for label, name, params, preds, n_cfg in results:
        loss = log_loss(preds, y)
        d, lo, hi = block_bootstrap_diff(loss[test], ref_loss[test], blocks[test])
        row = {
            "label": label, "rater": name, "params": params, "configs": n_cfg,
            "tune_ll": float(loss[tune].mean()), "test_ll": float(loss[test].mean()),
            "delta": d, "delta_lo": lo, "delta_hi": hi,
            "warm_ll": float(loss[warm].mean()) if warm.any() else float("nan"),
            "brier": float(((preds[test] - y[test]) ** 2).mean()),
            "acc": float(((preds[test] > 0.5) == y[test]).mean()),
            "ece": calibration_error(preds[test], y[test]),
        }
        summary.append(row)
        lines.append(
            f"| {label} | {n_cfg} | {row['tune_ll']:.4f} | {row['test_ll']:.4f} | "
            f"{d:+.4f} [{lo:+.4f}, {hi:+.4f}] | {row['warm_ll']:.4f} | {row['brier']:.4f} | "
            f"{row['acc']:.1%} | {row['ece']:.3f} |")
    lines += ["", "## Selected hyperparameters", ""]
    lines += [f"- **{r['label']}**: {fmt_params(r['params']) or '(defaults)'}" for r in summary]

    args.out.parent.mkdir(parents=True, exist_ok=True)
    Path(f"{args.out}.md").write_text("\n".join(lines) + "\n")
    Path(f"{args.out}.json").write_text(json.dumps(summary, indent=1, default=str))
    np.savez(f"{args.out}_preds.npz", game_id=[g.id for g in games], y=y,
             **{r[0]: r[3] for r in results})
    print("\n".join(lines))
    print(f"\nwrote {args.out}.md ({time.time() - t0:.0f}s total)")


if __name__ == "__main__":
    main()
