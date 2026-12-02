"""Hyperparameter grids shared by the benchmark scripts."""

import math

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
        "split_roles": [True],
        # pre-HiveMind sides: trust the inferred queen always / at P >= 0.8 / never (one rating)
        "legacy_queen_p": [0.0, 0.8, 2.0],
        # skill decay toward average over days without games (scripts/decay_sweep.py)
        "mu_halflife_days": [INF, 2920, 1460]}),
    ("Rolling logistic, queen/drone split", "RollingLogistic", {
        "C": [0.01, 0.03, 0.1, 0.3], "queen_scale": [1, 1.5, 2, 3], "halflife_days": [INF, 365, 120],
        "refit_every": [10]}),
]


# A second tuning stage (scripts/progressive.py): for each half-year, these grids are tried on top
# of the config the first stage chose, so they add a few hundred configs instead of multiplying the grid.
REFINE = {
    # team roles from event-log profiles (scripts/drone_duty.py): warriors who spend time not as
    # warriors predict losses beyond the ratings; the drone's own work and time add nothing to that
    "Weng-Lin, queen/drone split": {"b_wtime": [0, 1, 2, 3, 4]},
}

def latest_params(rater: str = "Weng-Lin, queen/drone split", stream: str = "hm+tourn",
                  path: str = "results/progressive_periods.json") -> dict:
    """The settings scripts/progressive.py chose for the latest half-year. JSON has no
    infinity, so an infinite setting comes back as null; restore it."""
    import json
    from pathlib import Path
    rows = [r for r in json.loads(Path(path).read_text()) if r["rater"] == rater and r["stream"] == stream]
    params = max(rows, key=lambda r: r["period"])["params"]
    return {k: INF if v is None else v for k, v in params.items()}
