"""Per-player event stats by role, for the dashboard's player pages.

Event stats come from killer-queen-synth-data-gen's per-player-game table
(data/derived/player_games.parquet, built from the HiveMind event logs and checked
against HiveMind's own stats). A seat belongs to a player when they signed in to it
(stale logins removed), or, for the queen seat only, when our rated lineup names the
queen (the queen's position is known even for inferred lineups; drones' are not).

Writes results/player_stats.json: one row per (player, role) with at least
MIN_GAMES stat games: per-game averages, uptimes as a share of game time, win rate.

    python scripts/export_player_stats.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import fresh_logins, read_hivemind  # noqa: E402
from kqtrueskill.paths import SYNTH_DIR  # noqa: E402
from kqtrueskill.roles import seat_roles_file  # noqa: E402

SYNTH = SYNTH_DIR
MIN_GAMES = 10

# (column in the output, how to compute it per game, roles it is shown for)
PER_GAME = {
    "kills": "kills", "deaths": "deaths", "queen_kills": "queen_kills",
    "military_kills": "military_kills", "drone_kills": "drone_kills",
    "kills_as_warrior": "all_kills_as_warrior", "kills_as_speed_warrior": "kills_as_speed_warrior",
    "berries": "berries", "berries_kicked": "berries_kicked", "snail_meters": "snail_meters",
    "snail_eats": "snail_eats", "eaten_by_snail": "eaten_by_snail", "bumps": "bumps",
    "bump_assists": "bump_assists",
}


def main() -> None:
    if not (SYNTH / "player_games.parquet").exists():
        # optional input (KQ_SYNTH_DIR): keep the previous refresh's stats rather than fail
        print(f"skipped: {SYNTH / 'player_games.parquet'} not found; results/player_stats.json left as it was")
        return
    pg = pd.read_parquet(SYNTH / "player_games.parquet",
                         columns=["game_id", "pid", "won", "warrior_uptime", "speed_warrior_uptime"]
                         + sorted(set(PER_GAME.values())))
    games = pd.read_parquet(SYNTH / "games.parquet", columns=["game_id", "length_sec", "start_time"])
    pg = pg.merge(games, on="game_id")

    g = read_hivemind("game.csv")
    ug = fresh_logins(read_hivemind("usergame.csv", usecols=["id", "game_id", "position_id", "user_id"])
                    .dropna(subset=["user_id"]), g)
    owner = {(int(a), int(b)): int(u) for a, b, u in ug[["game_id", "position_id", "user_id"]].itertuples(index=False)}
    # queen seats from rated lineups (covers inferred tournament lineups)
    for r in json.load(open("results/games.json")):
        for pos, side in ((2, "blue"), (1, "gold")):
            q = r[side][0]["id"]
            if q is not None:
                owner.setdefault((int(r["id"]), pos), int(q))

    pg["user_id"] = [owner.get((int(a), int(b))) for a, b in zip(pg.game_id, pg.pid)]
    pg = pg.dropna(subset=["user_id"])
    pg["user_id"] = pg.user_id.astype(int)
    pg["role"] = ["queen" if p in (1, 2) else "drone" for p in pg.pid]
    for out, col in PER_GAME.items():
        pg[out] = pg[col]
    pg["warrior_share"] = pg.warrior_uptime / pg.length_sec.clip(lower=1)
    pg["speed_warrior_share"] = pg.speed_warrior_uptime / pg.length_sec.clip(lower=1)
    pg["win"] = pg.won.astype(float)
    pg["minutes"] = pg.length_sec / 60

    # first speed warrior: the drone seat on each team that first had both speed and wings
    # (results/seat_roles.parquet, from the event logs; ties all count as first)
    # first speed: the drone seat that first took a speed gate, wings or not
    sr = pd.read_parquet(seat_roles_file(), columns=["game_id", "position_id", "first_sw_s", "first_speed_s"])
    sr["team"] = sr.position_id % 2
    first = sr.groupby(["game_id", "team"]).first_sw_s.transform("min")
    sr["first_sw"] = (sr.first_sw_s == first) & sr.first_sw_s.notna()
    sr["team_sw"] = first.notna()
    first_sp = sr.groupby(["game_id", "team"]).first_speed_s.transform("min")
    sr["first_speed"] = (sr.first_speed_s == first_sp) & sr.first_speed_s.notna()
    pg = pg.merge(sr[["game_id", "position_id", "first_sw", "team_sw", "first_speed"]].rename(columns={"position_id": "pid"}),
                  on=["game_id", "pid"], how="left")
    drone = pg.role == "drone"
    pg["first_sw"] = pg.first_sw.where(drone).astype(float)
    pg["first_speed"] = pg.first_speed.where(drone).astype(float)
    pg["first_sw_when_team_had_one"] = pg.first_sw.where(pg.team_sw == True)  # noqa: E712

    metrics = list(PER_GAME) + ["warrior_share", "speed_warrior_share", "first_sw", "first_sw_when_team_had_one", "first_speed",
                                "win", "minutes"]
    agg = pg.groupby(["user_id", "role"]).agg(stat_games=("game_id", "size"), last=("start_time", "max"),
                                               **{m: (m, "mean") for m in metrics}).reset_index()
    agg = agg[agg.stat_games >= MIN_GAMES]
    # warrior score, for ordering drones in lineups: standardized (over drones) speed-warrior time, kills as
    # warrior and queen kills, minus snail meters and berries. Positive = plays warrior, negative = plays drone/snail.
    d = agg.role == "drone"
    z = lambda c: (agg[c] - agg.loc[d, c].mean()) / agg.loc[d, c].std()  # noqa: E731
    agg["warrior_score"] = (z("speed_warrior_share") + z("kills_as_warrior") + z("queen_kills")
                            - z("snail_meters") - z("berries")).where(d)
    metrics = metrics + ["warrior_score"]
    rows = []
    for r in agg.itertuples(index=False):
        row = {"key": f"{r.user_id}:{r.role}", "id": int(r.user_id), "role": r.role,
               "stat_games": int(r.stat_games), "stats_through": str(r.last)[:10]}
        row.update({m: None if pd.isna(getattr(r, m)) else round(float(getattr(r, m)), 4) for m in metrics})
        rows.append(row)
    Path("results/player_stats.json").write_text(json.dumps(rows))
    by_role = pd.Series([r["role"] for r in rows]).value_counts().to_dict()
    print(f"wrote results/player_stats.json: {len(rows)} (player, role) rows with {MIN_GAMES}+ stat games {by_role}; "
          f"{len(pg)} attributed player-games, through {str(pg.start_time.max())[:10]}")


if __name__ == "__main__":
    main()
