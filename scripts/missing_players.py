"""Who is most missing from the ratings: strong tournament finishers, especially speed warriors.

For every player on a HiveMind tournament roster:
  big_top3     top-3 finishes at tournaments with >= BIG teams
  sw_share     share of their logged-in drone games where they were their team's primary
               speed warrior (the drone seat with the most warrior-with-speed time, >= 20 s)
  team_games   games their teams played at tournaments up to the end of the game export
  rated        of those, games that made it into the ratings with them in the lineup
  missing      team_games - rated, with the most common reason
Ranks by priority = games missed on big-tournament top-3 teams x (0.5 + sw_share), with an
unknown sw_share counted as 0.5.
Players who never log in have no measured sw_share; they are flagged, not dropped.

Writes results/missing_players.csv.

    python scripts/missing_players.py
"""

from __future__ import annotations

import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import BLUE_DRONES, DEFAULT_DATA_DIR, GOLD_DRONES, load_games, read_hivemind  # noqa: E402
from kqtrueskill.stale import drop_stale  # noqa: E402
from kqtrueskill.tournament import (DEFAULT_SHEETS_DIR, _load_rosters, load_tournament_games,  # noqa: E402
                                    norm_name)

BIG = 12          # teams for a tournament to count as big
MIN_SW_S = 20.0   # seconds as speed warrior to count as a team's primary speed warrior


def main() -> None:
    g = read_hivemind("game.csv")
    ug = read_hivemind("usergame.csv", usecols=["game_id", "position_id", "user_id", "name"])
    logins = drop_stale(ug.dropna(subset=["user_id"]).drop_duplicates(["game_id", "position_id"]), g)
    logins = logins.assign(user_id=logins.user_id.astype(int))

    # --- speed warrior share from logged-in drone seats
    seats = pd.read_parquet("results/seat_roles.parquet")
    seats["team"] = seats.position_id % 2
    top = seats[seats.sw_s >= MIN_SW_S].sort_values("sw_s", ascending=False).drop_duplicates(["game_id", "team"])
    primary = set(zip(top.game_id, top.position_id))
    drone_logins = logins[logins.position_id.isin(BLUE_DRONES + GOLD_DRONES)
                          & logins.game_id.isin(seats.game_id.unique())]
    sw = drone_logins.assign(primary=[(gid, pos) in primary for gid, pos in
                                      zip(drone_logins.game_id, drone_logins.position_id)])
    sw_stats = sw.groupby("user_id").agg(drone_games=("primary", "size"), primary_sw=("primary", "sum"))
    sw_secs = drone_logins.merge(seats, on=["game_id", "position_id"]).groupby("user_id").sw_s.sum()

    # --- rosters, placements, tournament sizes
    rosters = _load_rosters(DEFAULT_SHEETS_DIR, ug)
    tours = pd.read_csv(DEFAULT_SHEETS_DIR / "hivemind/tournaments.csv").set_index("tournament_id")
    placements = pd.read_csv(DEFAULT_SHEETS_DIR / "challonge/placements.csv")
    hm = {x.id: x for x in load_games()}
    tourn, stats = load_tournament_games()
    used = dict(hm)
    used.update({x.id: x for x in tourn if x.id not in used})
    data_end = max(x.start for x in used.values()).strftime("%Y-%m-%d")

    games_of: dict[int, list[int]] = defaultdict(list)
    for gid, (bt, gtm) in stats.teams_of.items():
        games_of[bt].append(gid)
        games_of[gtm].append(gid)

    top3: dict[int, list[str]] = defaultdict(list)          # user -> ["KQ 45 #1", ...]
    top3_teams: dict[int, set[int]] = defaultdict(set)
    for p in placements.itertuples():
        if str(p.date) > data_end:
            continue
        size = tours.num_teams.get(int(p.tournament_id), 0)
        if size < BIG:
            continue
        team = rosters.team_ids.get((int(p.tournament_id), norm_name(p.team)))
        for u in rosters.roster.get(team, []) if team else []:
            top3[u].append(f"{p.tournament} #{p.place}")
            top3_teams[u].add(team)

    names = logins.dropna(subset=["name"]).groupby("user_id").name.agg(lambda s: s.value_counts().index[0]).to_dict()
    for pl in json.load(open(DEFAULT_SHEETS_DIR / "hivemind/raw/player.json")):
        names.setdefault(int(pl["user"]) if pl["user"] else -int(pl["id"]), pl["name"])
    n_logins = Counter(logins.user_id)

    rows = []
    member_of: dict[int, list[int]] = defaultdict(list)
    for team, members in rosters.roster.items():
        for u in members:
            member_of[u].append(team)
    for u, teams in member_of.items():
        if not top3.get(u):
            continue
        tg = [gid for t in teams for gid in games_of.get(t, [])]
        rated = [gid for gid in tg if gid in used and u in
                 (used[gid].blue.queen, *used[gid].blue.drones, used[gid].gold.queen, *used[gid].gold.drones)]
        big_tg = [gid for t in top3_teams[u] for gid in games_of.get(t, [])]
        big_missing = sum(gid not in set(rated) for gid in big_tg)
        reasons = Counter(why for t in teams for gid in games_of.get(t, []) if gid not in used
                          for tt, why in stats.dropped_games.get(gid, []) if tt == t)
        s = sw_stats.loc[u] if u in sw_stats.index else None
        rows.append({
            "name": names.get(u, f"#{u}"), "user_id": u, "logins": n_logins.get(u, 0),
            "big_top3": len(top3[u]), "finishes": "; ".join(top3[u][:6]),
            "sw_share": round(s.primary_sw / s.drone_games, 3) if s is not None and s.drone_games >= 10 else None,
            "drone_games_logged": int(s.drone_games) if s is not None else 0,
            "sw_minutes": round(sw_secs.get(u, 0) / 60),
            "team_games": len(tg), "rated": len(rated), "missing": len(tg) - len(rated),
            "big_top3_missing": big_missing,
            "main_reason": reasons.most_common(1)[0][0] if reasons else ("opponent unresolved" if len(tg) > len(rated) else ""),
        })
    df = pd.DataFrame(rows)
    # what you asked for: strong finishers who play speed warrior a lot; unknown share counts as neutral
    df["priority"] = (df.big_top3_missing * (0.5 + df.sw_share.fillna(0.5))).round(1)
    df = df.sort_values(["priority", "missing"], ascending=False)
    df.to_csv("results/missing_players.csv", index=False)
    print(f"{len(df)} players with a top-3 finish at a {BIG}+ team tournament (up to {data_end}); "
          f"{(df.big_top3_missing > 0).sum()} are missing games from those runs")
    return df


if __name__ == "__main__":
    df = main()
    with pd.option_context("display.width", 250, "display.max_colwidth", 50):
        print(df.head(30)[["name", "priority", "logins", "big_top3", "sw_share", "drone_games_logged", "team_games", "rated",
                           "missing", "big_top3_missing", "main_reason"]].to_string(index=False))
