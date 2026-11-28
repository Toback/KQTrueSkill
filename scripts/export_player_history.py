"""Per-player rating history: one row per (player, role, day played), for the dashboard's player chart.

Replays the same Weng-Lin queen/drone rater as export_ratings.py over the same game stream and,
at the end of each day (Pacific), records for everyone who played that day:
  mu, sigma, seat win % (final reference scale, as in export_ratings.py), cumulative games,
  that day's games and wins, the tournament they played (if any) with their team and placing,
  and their leaderboard rank that day: among players in the role with MIN_GAMES+ games who
  played in the past year, ordered by mu - sigma (the same order as seat_win_lo).
Players with fewer than KEEP_MIN games in a role are left out.

    python scripts/export_player_history.py   # after export_ratings.py
writes results/player_history.json.
"""

from __future__ import annotations

import csv
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from kqtrueskill.data import seats  # noqa: E402
from kqtrueskill.raters import WengLin, sigmoid  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402
from kqtrueskill.tournament import DEFAULT_SHEETS_DIR, is_anonymous, norm_name  # noqa: E402

MIN_GAMES = 25      # leaderboard default
ACTIVE_DAYS = 365   # leaderboard default
KEEP_MIN = 10


def main() -> None:
    final = json.loads((ROOT / "results/ratings.json").read_text())
    params = final["params"]
    games, tstats = load_stream()  # includes 2016-2020 games from the old spreadsheets

    tours = pd.read_csv(DEFAULT_SHEETS_DIR / "hivemind/tournaments.csv").set_index("tournament_id").name.to_dict()
    place = {}
    pf = DEFAULT_SHEETS_DIR / "challonge/placements.csv"
    if pf.exists():
        for r in csv.DictReader(open(pf)):
            place.setdefault((int(r["tournament_id"]), norm_name(r["team"])), int(r["place"]))

    r = WengLin(**params)
    count: Counter = Counter()
    last_day: dict = {}
    rows = []
    day_stats: dict = defaultdict(lambda: [0, 0, Counter()])   # m -> [games, wins, Counter((tid, team))]

    def close_day(day: str) -> None:
        if not day_stats:
            return
        dnum = pd.Timestamp(day).toordinal()
        # rank pools per role at the end of this day
        pools = {}
        for role in ("queen", "drone"):
            ms = [m for m in r.mu if m[1] == role and count[m] >= MIN_GAMES and not is_anonymous(m[0])
                  and dnum - last_day.get(m, -10 ** 9) <= ACTIVE_DAYS]
            score = np.array([r.mu[m] - math.sqrt(r.var[m]) for m in ms])
            order = np.argsort(-score, kind="stable")
            pools[role] = ({ms[i]: k + 1 for k, i in enumerate(order)}, len(ms))
        for m, (dg, dw, evs) in day_stats.items():
            if is_anonymous(m[0]) or m[1] == "legacy":
                continue
            (tid, team), _ = evs.most_common(1)[0] if evs else ((None, ""), 0)
            rk, pool = pools[m[1]]
            rows.append({"key": f"{m[0]}:{m[1]}", "id": m[0], "role": m[1], "d": day,
                         "mu": r.mu[m], "sg": math.sqrt(r.var[m]), "g": count[m], "dg": dg, "dw": dw,
                         "rk": rk.get(m), "n": pool,
                         "ev": tours.get(tid, "") if tid else "", "tid": tid, "team": team or "",
                         "pl": place.get((tid, norm_name(team))) if tid else None})
        day_stats.clear()

    cur = None
    for g in games:
        day = g.start.tz_convert("America/Los_Angeles").strftime("%Y-%m-%d")
        if day != cur:
            if cur is not None:
                close_day(cur)
            cur = day
        r.update(g)
        tid = tstats.tournament_of.get(g.id)
        dnum = pd.Timestamp(day).toordinal()
        for team, won, tname in ((g.blue, g.blue_won, g.blue_team_name), (g.gold, not g.blue_won, g.gold_team_name)):
            for m in seats(g, team, r.legacy_queen_p):
                count[m] += 1
                last_day[m] = dnum
                s = day_stats[m]
                s[0] += 1
                s[1] += int(won)
                if tid:
                    s[2][(tid, tname or "")] += 1
    close_day(cur)

    est = [r.var[m] for m in r.var if count[m] >= 20 and m[1] != "legacy"]
    v_ref = float(np.median(est))
    c = math.sqrt(2 * (r.w_q ** 2 + 4) * (v_ref + r.tau2) + 2 * r.BETA ** 2)
    w = {"queen": r.w_q, "drone": 1.0}
    keep = {f"{m[0]}:{m[1]}" for m in r.mu if count[m] >= KEEP_MIN}
    out = []
    for row in rows:
        if row["key"] not in keep:
            continue
        k = w[row["role"]]
        row["sw"] = round(sigmoid(k * row["mu"] / c), 4)
        row["lo"] = round(sigmoid(k * (row["mu"] - row["sg"]) / c), 3)  # seat win at mu -/+ sigma
        row["hi"] = round(sigmoid(k * (row["mu"] + row["sg"]) / c), 3)
        row["mu"], row["sg"] = round(row["mu"], 3), round(row["sg"], 3)
        if not row["tid"]:
            for f in ("ev", "tid", "team", "pl"):
                row.pop(f)
        out.append(row)
    Path("results/player_history.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print(f"wrote results/player_history.json: {len(out)} rows, {len(keep)} (player, role)")


if __name__ == "__main__":
    main()
