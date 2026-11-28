"""Do 2016-2020 results help? Start linked players at a scaled legacy rating instead of 0.

Runs production Weng-Lin (queen/drone split) over the hm+tournament stream with
prior_mu = (s_drone * legacy_mu, s_queen * legacy_mu) for every account that
scripts/legacy_import.py linked, for a grid of scales. Scales are chosen on games
before 2023 and scored on 2023+, plus on "cold" games: a linked player within their
first 30 games in that role.

    python scripts/legacy_prior.py      (after scripts/legacy_import.py)
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import load_games  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff, log_loss, run_grid  # noqa: E402
from kqtrueskill.tournament import load_tournament_games  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
PROD = {"sigma0": 0.25, "sigma0_queen": 1, "tau": 0, "tau_day": 0.01, "queen_weight": 2, "k_side": 0.01,
        "split_roles": True}
SCALES_D = [0, 0.5, 1, 2, 4, 8]
SCALES_Q = [0, 1, 2, 3, 4]
SPLIT = pd.Timestamp("2023-01-01", tz="UTC")
COLD = 30


def main() -> None:
    leg = pd.read_csv(ROOT / "results/legacy_ratings.csv").dropna(subset=["user_id"])
    leg_mu = leg.groupby(leg.user_id.astype(int)).mu.mean().to_dict()

    hm = load_games()
    tourn, _ = load_tournament_games()
    hm_ids = {g.id for g in hm}
    games = sorted(hm + [g for g in tourn if g.id not in hm_ids], key=lambda g: (g.start, g.id))
    y = np.array([g.blue_won for g in games], float)
    t = pd.DatetimeIndex([g.start for g in games])
    blocks = np.array([g.session for g in games])

    seen: Counter = Counter()
    cold = np.zeros(len(games), bool)
    linked_in = np.zeros(len(games), bool)
    for i, g in enumerate(games):
        for m in g.blue.members() + g.gold.members():
            if m[0] in leg_mu:
                linked_in[i] = True
                cold[i] |= seen[m] < COLD
            seen[m] += 1

    grid = []
    for sd in SCALES_D:
        for sq in SCALES_Q:
            prior = {}
            for u, mu in leg_mu.items():
                prior[(u, "drone")] = sd * mu
                prior[(u, "queen")] = sq * mu
            grid.append(({"s_drone": sd, "s_queen": sq}, {**PROD, "prior_mu": prior}))
    configs = [label for label, _ in grid]
    _, preds = run_grid("WengLin", {**{k: [v] for k, v in PROD.items()}, "prior_mu": [p["prior_mu"] for _, p in grid]}, games)
    losses = np.stack([log_loss(p, y) for p in preds])

    early, late = t < SPLIT, t >= SPLIT
    best = int(np.argmin(losses[:, early].mean(1)))
    base = 0
    lines = ["# Starting HiveMind-era ratings from 2016–2020 results", "",
             f"{len(leg_mu)} linked accounts get starting μ = scale × legacy μ (results/legacy_ratings.csv); "
             f"everyone else starts at 0. Production Weng-Lin otherwise. {len(games):,} games; "
             f"{linked_in.sum():,} include a linked player; {cold.sum():,} are 'cold' (a linked player within "
             f"their first {COLD} games in that role).", "",
             f"Scale chosen on games before {SPLIT:%Y-%m-%d}: **drone ×{configs[best]['s_drone']}, "
             f"queen ×{configs[best]['s_queen']}**.", "",
             "| Games | n | LL, no prior | LL, chosen prior | Δ [95% CI] |", "|---|---|---|---|---|"]
    for name, m in [("before 2023 (tuning)", early), ("2023+ (test)", late), ("cold, before 2023", early & cold),
                    ("cold, 2023+", late & cold), ("all", np.ones(len(games), bool))]:
        if not m.any():
            continue
        d, lo, hi = block_bootstrap_diff(losses[best, m], losses[base, m], blocks[m])
        lines.append(f"| {name} | {m.sum():,} | {losses[base, m].mean():.4f} | {losses[best, m].mean():.4f} | "
                     f"{d:+.4f} [{lo:+.4f}, {hi:+.4f}] |")
    lines += ["", "## Every scale, log loss on games before 2023 (cold games in parentheses)", "",
              "| drone \\ queen | " + " | ".join(f"×{q}" for q in SCALES_Q) + " |",
              "|---|" + "---|" * len(SCALES_Q)]
    for sd in SCALES_D:
        cells = []
        for sq in SCALES_Q:
            i = configs.index({"s_drone": sd, "s_queen": sq})
            cells.append(f"{losses[i, early].mean():.4f} ({losses[i, early & cold].mean():.4f})")
        lines.append(f"| ×{sd} | " + " | ".join(cells) + " |")
    (ROOT / "results/legacy_prior.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
