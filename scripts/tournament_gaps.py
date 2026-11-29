"""Where are high-quality tournament games missing from the ratings?

A. HiveMind tournaments: mean KQuity quality score (game_quality_classifier) x seats in the
   late games (last 5 matches) that the rating stream lost, because the game was dropped
   (counts all 10 seats) or a seat was filled anonymously.
B. Untagged events: cabinet-days with no tournament_match_id but many high-quality games and
   logins from several scenes (e.g. ECC 2022), which never reach the tournament step.

    ~/envs/pytorch/bin/python scripts/tournament_gaps.py
writes results/tournament_gaps.{md,csv} and results/untagged_event_days.csv.
"""
from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from kqtrueskill.data import DEFAULT_DATA_DIR, read_hivemind  # noqa: E402
from kqtrueskill.paths import KQUITY_DIR  # noqa: E402
from kqtrueskill.tournament import DEFAULT_SHEETS_DIR, is_anonymous, load_tournament_games  # noqa: E402

SCORES = KQUITY_DIR / "quality_cache/game_scores.parquet"
LATE_MATCHES = 5


def main():
    q = pd.read_parquet(SCORES).set_index("game_id").quality_score
    g = read_hivemind("game.csv", usecols=["id", "start_time", "cabinet_name", "tournament_match_id"])
    g["t"] = pd.to_datetime(g.start_time, utc=True, format="mixed")
    g["quality"] = g.id.map(q)
    tg, st = load_tournament_games()
    kept = {x.id: x for x in tg}
    tours = pd.read_csv(DEFAULT_SHEETS_DIR / "hivemind/tournaments.csv").set_index("tournament_id")

    gi = g.set_index("id")
    by_tour = defaultdict(list)
    for gid, t in st.tournament_of.items():
        by_tour[t].append(gid)
    rows = []
    for t, gids in by_tour.items():
        d = gi.loc[[x for x in gids if x in gi.index]]
        last = d.groupby("tournament_match_id").t.max().sort_values().index[-LATE_MATCHES:]
        late = d[d.tournament_match_id.isin(last)]
        lost, dropped, why = 0, 0, Counter()
        for gid in late.index:
            if gid in kept:
                x = kept[gid]
                lost += sum(is_anonymous(m) for s in (x.blue, x.gold) for m in [s.queen, *s.drones])
            else:
                lost += 10
                dropped += 1
                why.update(w for _, w in st.dropped_games.get(gid, []))
        all_kept = sum(x in kept for x in gids)
        lost_q = float(d[~d.index.isin(list(kept))].quality.sum())
        rows.append(dict(
            tournament_id=t, tournament=tours.name.get(t, ""), date=tours.date.get(t, ""), teams=tours.num_teams.get(t, ""),
            games=len(d), games_rated=all_kept, mean_quality=round(d.quality.mean(), 3),
            late_games=len(late), late_mean_quality=round(late.quality.mean(), 3), late_dropped=dropped,
            late_seats_lost=lost, quality_games_dropped=round(lost_q, 1), late_drop_reasons="; ".join(f"{k} {v}" for k, v in why.most_common()),
            priority=round(late.quality.mean() * lost, 1) if len(late) else 0.0))
    df = pd.DataFrame(rows).sort_values("priority", ascending=False)
    df.to_csv(ROOT / "results/tournament_gaps.csv", index=False)

    # B. untagged multi-scene cabinet-days
    ug = read_hivemind("usergame.csv", usecols=["game_id", "user_id", "scene"])
    u = g[g.tournament_match_id.isna() & (g.cabinet_name != "glitch")][["id", "t", "cabinet_name", "quality"]]
    u = u.assign(day=u.t.dt.tz_convert("America/Los_Angeles").dt.strftime("%Y-%m-%d"))
    logins = ug.dropna(subset=["user_id"]).groupby("game_id").user_id.nunique()
    u["logins"] = u.id.map(logins).fillna(0)
    sc = ug.dropna(subset=["scene"]).merge(u[["id", "day", "cabinet_name"]], left_on="game_id", right_on="id")
    sc = sc.drop_duplicates(["day", "cabinet_name", "user_id"]).groupby(["day", "cabinet_name", "scene"]).size()
    agg = u.groupby(["day", "cabinet_name"]).agg(games=("id", "size"), mean_quality=("quality", "mean"),
                                                 hq_games=("quality", lambda s: int((s >= 0.43).sum())),
                                                 full_login=("logins", lambda s: (s >= 10).mean()))
    per = {k: grp.droplevel([0, 1]).sort_values(ascending=False) for k, grp in sc.groupby(level=[0, 1])}
    agg["scenes"] = [int((per[k] >= 3).sum()) if k in per else 0 for k in agg.index]
    agg["players"] = [int(per[k].sum()) if k in per else 0 for k in agg.index]
    agg["top_scenes"] = [", ".join(f"{a} {b}" for a, b in per[k].head(5).items()) if k in per else "" for k in agg.index]
    agg["priority"] = (agg.hq_games * agg.mean_quality * (1 - agg.full_login)).round(1)
    ev = agg[(agg.scenes >= 3) & (agg.hq_games >= 40)].sort_values("priority", ascending=False)
    ev.to_csv(ROOT / "results/untagged_event_days.csv")

    md = ["# Tournament gaps", "",
          "Priority = late-game mean quality × seats the rating stream lost in the last "
          f"{LATE_MATCHES} matches (a dropped game counts all 10 seats). Quality is KQuity's game quality classifier "
          "(the 99%-of-tournament-games threshold is 0.43).", "",
          "## A. HiveMind tournaments", "",
          "| tournament | date | teams | games (rated) | mean q | late q | late dropped / games | late seats lost | priority | late drop reasons |",
          "|---|---|---|---|---|---|---|---|---|---|"]
    for r in df.head(30).itertuples():
        md.append(f"| {r.tournament} | {r.date} | {r.teams} | {r.games} ({r.games_rated}) | {r.mean_quality} | {r.late_mean_quality} | "
                  f"{r.late_dropped}/{r.late_games} | {r.late_seats_lost} | {r.priority} | {r.late_drop_reasons} |")
    big = df[pd.to_numeric(df.teams, errors="coerce") >= 10].sort_values("quality_games_dropped", ascending=False)
    md += ["", "## A2. Tournaments with 10+ teams, by quality-weighted games dropped (all rounds)", "",
           "| tournament | date | teams | games | rated | quality-weighted dropped | mean q | late dropped / games | late drop reasons |",
           "|---|---|---|---|---|---|---|---|---|"]
    for r in big.head(30).itertuples():
        md.append(f"| {r.tournament} | {r.date} | {r.teams} | {r.games} | {r.games_rated} | {r.quality_games_dropped} | {r.mean_quality} | "
                  f"{r.late_dropped}/{r.late_games} | {r.late_drop_reasons} |")
    md += ["", "## B. Untagged cabinet-days (no tournament_match_id; ≥3 scenes with ≥3 players; ≥40 games with q ≥ 0.43)", "",
           "| day (PT) | cabinet | games | q ≥ 0.43 | mean q | all 10 logged in | players | scenes | priority |", "|---|---|---|---|---|---|---|---|---|"]
    for (d, c), r in ev.head(30).iterrows():
        md.append(f"| {d} | {c} | {r.games} | {r.hq_games} | {r.mean_quality:.3f} | {r.full_login:.0%} | {r.players} | {r.top_scenes} | {r.priority} |")
    (ROOT / "results/tournament_gaps.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
