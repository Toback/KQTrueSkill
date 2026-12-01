"""Does a team suffer when none of its drones is willing to drone, or when its warriors drone?

Each player's drone rate is the share of game time they spend not as a warrior, from the event
logs of every earlier HiveMind game they signed in to (scripts/seat_roles.py), shrunk toward the
population mean with PRIOR_GAMES pseudo-games. Only games that started before the one being
predicted count. On each team the drone with the highest rate is the designated drone (the
other three are warriors), and the team's duty D is that rate. A team whose D is below a
threshold t is penalized:

    logit P(blue) = Weng-Lin logit - beta * (max(0, t - D_blue) - max(0, t - D_gold))

A second term uses the warriors' (the other three's) mean drone rate W:
    logit P(blue) = Weng-Lin logit - beta_warriors * (W_blue - W_gold)

The terms change predictions only; Weng-Lin's updates are unchanged. beta and t are tuned per
half-year with the production Weng-Lin settings, and 2023+ games are scored as in
scripts/progressive.py. Writes results/drone_duty.md and .json.

    python scripts/drone_duty.py
"""

from __future__ import annotations

import bisect
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from kqtrueskill.data import read_hivemind  # noqa: E402
from kqtrueskill.grids import latest_params  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff, log_loss  # noqa: E402
from kqtrueskill.raters import RATERS, WengLin, logit, sigmoid  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402
from progressive import evaluate  # noqa: E402

PRIOR_GAMES = 10
THRESHOLDS = [0.6, 0.7, 0.8, 0.9]
BETAS = [0.5, 1, 2, 4]
WARRIOR_BETAS = [0.0, 0.5, 1, 1.5, 2, 3, 4]


class WengLinDroneDuty(WengLin):
    """duty[game id] = (blue D, gold D, blue warriors' mean drone rate, gold's)."""

    def __init__(self, duty: dict[int, tuple[float, float, float, float]], beta: float = 0.0,
                 threshold: float = 0.7, beta_warriors: float = 0.0, **kw):
        super().__init__(**kw)
        self.duty, self.beta, self.t, self.bw = duty, beta, threshold, beta_warriors

    def predict(self, g) -> float:
        p = super().predict(g)
        d = self.duty.get(g.id)
        if (not self.beta and not self.bw) or d is None:
            return p
        pen = max(0.0, self.t - d[0]) - max(0.0, self.t - d[1])
        return sigmoid(logit(min(max(p, 1e-9), 1 - 1e-9)) - self.beta * pen - self.bw * (d[2] - d[3]))


RATERS["WengLinDroneDuty"] = WengLinDroneDuty


def drone_rates():
    """user -> (sorted start times, cumulative drone-share sums) over their logged drone seats."""
    sr = pd.read_parquet("results/seat_roles.parquet", columns=["game_id", "position_id", "sw_s", "vw_s", "game_s"])
    sr = sr[sr.game_s > 60]
    sr["share"] = 1 - (sr.sw_s + sr.vw_s) / sr.game_s
    ug = read_hivemind("usergame.csv", usecols=["game_id", "position_id", "user_id"]).dropna()
    g = read_hivemind("game.csv", usecols=["id", "start_time"]).rename(columns={"id": "game_id"})
    g["t"] = pd.to_datetime(g.start_time, utc=True, format="mixed").astype("int64") // 10**9
    m = sr.merge(ug, on=["game_id", "position_id"]).merge(g[["game_id", "t"]], on="game_id")
    prior = float(m.share.mean())
    out = {}
    for u, d in m.sort_values("t").groupby("user_id"):
        out[int(u)] = (d.t.to_numpy(), np.concatenate([[0.0], np.cumsum(d.share.to_numpy())]))
    return out, prior


def main() -> None:
    games, _ = load_stream()
    rates, prior = drone_rates()

    def rate(u: int, t: int) -> float:
        if u <= 0 or u not in rates:
            return prior
        ts, cs = rates[u]
        n = bisect.bisect_left(ts, t)
        return (cs[n] + PRIOR_GAMES * prior) / (n + PRIOR_GAMES)

    duty = {}
    for g in games:
        if g.source == "legacy":
            continue
        t = int(g.start.timestamp())
        rb = sorted((rate(u, t) for u in g.blue.drones), reverse=True)
        rg = sorted((rate(u, t) for u in g.gold.drones), reverse=True)
        duty[g.id] = (rb[0], rg[0], float(np.mean(rb[1:])), float(np.mean(rg[1:])))

    params = latest_params()
    base = {k: [v] for k, v in params.items()}
    raters = [("Weng-Lin", "WengLinDroneDuty", {**base, "duty": [duty], "beta": [0.0]}),
              ("Weng-Lin + drone duty", "WengLinDroneDuty",
               {**base, "duty": [duty], "beta": [0.0] + BETAS, "threshold": THRESHOLDS}),
              ("Weng-Lin + warriors' drone rate", "WengLinDroneDuty",
               {**base, "duty": [duty], "beta_warriors": WARRIOR_BETAS})]
    rows, stitched = evaluate(games, raters)

    y = np.array([g.blue_won for g in games], float)
    src = np.array([g.source for g in games])
    blocks = np.array([g.session for g in games])
    low = np.array([g.id in duty and min(duty[g.id][:2]) < 0.6 for g in games])
    ref = stitched["Weng-Lin"]
    scored = ~np.isnan(ref)
    lines = ["# Drone duty and warriors who drone (log loss in bits, 2023+)", "",
             f"Drone rate = share of game time not as a warrior, from earlier event logs, shrunk toward the mean "
             f"({prior:.2f}) with {PRIOR_GAMES} pseudo-games. On each team the drone with the highest rate is the "
             "designated drone (duty D = its rate); the other three are the warriors. Two terms are tested on top of "
             "production Weng-Lin, each tuned per half-year: a penalty when D is below a threshold t, and a term in the "
             "warriors' mean drone rate.", "",
             "| Term | Games | n | Weng-Lin | With term | Δ [95% CI] |", "|---|---|---|---|---|---|"]
    summary = {}
    for label in ("Weng-Lin + drone duty", "Weng-Lin + warriors' drone rate"):
        p = stitched[label]
        for name, m in [("logged-in", scored & (src == "hm")), ("tournament", scored & (src == "tournament")),
                        ("logged-in, a team with D < 0.6", scored & (src == "hm") & low),
                        ("tournament, a team with D < 0.6", scored & (src == "tournament") & low)]:
            a, b = log_loss(p[m], y[m]), log_loss(ref[m], y[m])
            d, lo, hi = block_bootstrap_diff(a, b, blocks[m])
            summary[f"{label} | {name}"] = {"n": int(m.sum()), "base": float(b.mean()), "with": float(a.mean()),
                                            "d": d, "lo": lo, "hi": hi}
            lines.append(f"| {label.removeprefix('Weng-Lin + ')} | {name} | {m.sum():,} | {b.mean():.4f} | {a.mean():.4f} | "
                         f"{d:+.4f} [{lo:+.4f}, {hi:+.4f}] |")
    df = pd.DataFrame(rows)
    chosen = {}
    for label, keys in (("Weng-Lin + drone duty", ("beta", "threshold")), ("Weng-Lin + warriors' drone rate", ("beta_warriors",))):
        c = df[(df.rater == label) & (df.source == "tournament")]
        chosen[label] = [{"period": r.period, **{k: r.params.get(k) for k in keys}} for r in c.itertuples()]
        lines += ["", f"{label}, chosen per half-year: " + "; ".join(
            f"{x['period']} " + ", ".join(f"{k}={x[k]}" for k in keys) for x in chosen[label])]
    ds = np.array([v for d in duty.values() for v in d[:2]])
    ws = np.array([v for d in duty.values() for v in d[2:]])
    lines += ["", f"Team duty D across rated games: median {np.median(ds):.2f}; {np.mean(ds < 0.6):.0%} of team-games "
              f"below 0.6. Warriors' mean drone rate: median {np.median(ws):.2f}, middle half "
              f"{np.percentile(ws, 25):.2f}–{np.percentile(ws, 75):.2f}."]
    Path("results/drone_duty.md").write_text("\n".join(lines) + "\n")
    Path("results/drone_duty.json").write_text(json.dumps(
        {"summary": summary, "chosen": chosen,
         "duty_hist": np.histogram(ds, bins=np.linspace(0, 1, 21))[0].tolist(),
         "warrior_hist": np.histogram(ws, bins=np.linspace(0, 1, 21))[0].tolist()}, indent=1))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
