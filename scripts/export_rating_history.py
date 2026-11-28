"""Month-end rating history for the leaderboard's top players, for the dashboard's swim-lane chart.

Replays the same Weng-Lin queen/drone rater as export_ratings.py (same params, same game stream)
and records each tracked player's mu, sigma and seat win % at the end of every month they had
played by. Tracked = the top TOP_N per role by the leaderboard's ranking (seat_win_lo), among
players with MIN_GAMES+ games in the role. Seat win % uses the final reference scale from
results/ratings.json so values are comparable across months.

    python scripts/export_rating_history.py   # after export_ratings.py
writes results/rating_history.json.
"""

from __future__ import annotations

import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import load_games  # noqa: E402
from kqtrueskill.raters import WengLin, sigmoid  # noqa: E402
from kqtrueskill.tournament import load_tournament_games  # noqa: E402

TOP_N = 40
MIN_GAMES = 25


def main() -> None:
    final = json.loads(Path("results/ratings.json").read_text())
    params = final["params"]
    tracked = {}
    for role in ("queen", "drone"):
        ps = sorted((p for p in final["players"] if p["role"] == role and p["games"] >= MIN_GAMES and p["id"] > 0),
                    key=lambda p: -p["seat_win_lo"])[:TOP_N]
        tracked.update({(p["id"], role): p["name"] for p in ps})

    hm = load_games()
    tourn, _ = load_tournament_games()
    ids = {g.id for g in hm}
    games = sorted(hm + [g for g in tourn if g.id not in ids], key=lambda g: (g.start, g.id))

    r = WengLin(**params)
    count: Counter = Counter()
    rows = []

    def snap(month_end: pd.Timestamp) -> None:
        day = month_end.timestamp() / 86400
        for m, name in tracked.items():
            if count[m] == 0:
                continue
            mu, var = r._prior(m, day)
            rows.append({"key": f"{m[0]}:{m[1]}", "id": m[0], "role": m[1], "name": name,
                         "month": month_end.strftime("%Y-%m"), "mu": mu, "sigma": math.sqrt(var), "games": count[m]})

    month = None
    for g in games:
        gm = g.start.tz_convert("UTC").to_period("M")
        if month is not None and gm != month:
            snap(month.to_timestamp(how="end").tz_localize("UTC"))
        month = gm
        r.update(g)
        for team in (g.blue, g.gold):
            for m in team.members():
                count[m] += 1
    snap(month.to_timestamp(how="end").tz_localize("UTC"))

    # seat win % on the final reference scale (same as export_ratings.py)
    est = [r.var[m] for m in r.var if count[m] >= 20]
    v_ref = float(np.median(est))
    c = math.sqrt(2 * (r.w_q ** 2 + 4) * (v_ref + r.tau2) + 2 * r.BETA ** 2)
    w = {"queen": r.w_q, "drone": 1.0}
    for row in rows:
        k = w[row["role"]]
        row["seat_win"] = round(sigmoid(k * row["mu"] / c), 4)
        row["seat_win_lo"] = round(sigmoid(k * (row["mu"] - row["sigma"]) / c), 4)
        row["seat_win_hi"] = round(sigmoid(k * (row["mu"] + row["sigma"]) / c), 4)
        row["mu"], row["sigma"] = round(row["mu"], 4), round(row["sigma"], 4)
    Path("results/rating_history.json").write_text(json.dumps(rows, ensure_ascii=False))
    print(f"wrote results/rating_history.json: {len(rows)} rows, {len(tracked)} players")


if __name__ == "__main__":
    main()
