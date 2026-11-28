"""Write a synthetic HiveMind export and tournament-sheets tree, for benchmarking without real data.

The layout and columns match what kqtrueskill.data and kqtrueskill.tournament read:

    <out>/hivemind/game.csv, usergame.csv                  (point KQ_DATA_DIR here)
    <out>/sheets/hivemind/raw/{player,team}.json,
           hivemind/tournaments.csv, sheets_index.csv,
           sheets/<year>-<slug>/Sheet1.csv                   (point KQ_SHEETS_DIR here)

Players have hidden queen and drone skills, so ratings have something to learn.
Seats log in with a per-player probability and logins persist on a cabinet until
replaced or cleared, so stale logins and partial logins occur as in the real data.

    python scripts/make_synthetic_data.py --out /tmp/kqsynth            # ~ real scale
    python scripts/make_synthetic_data.py --out /tmp/kqsmall --scale 0.2
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

MAPS = ["map_day", "map_night", "map_dusk", "map_twilight"]
WIN_CONDITIONS = ["military", "economic", "snail"]
WORDS = ("bee hive honey sting queen drone snail berry gate warrior wing nectar pollen comb "
         "swarm buzz crown royal gold blue dusk dawn night day twilight sky storm thunder").split()
START, END = pd.Timestamp("2021-11-01", tz="UTC"), pd.Timestamp("2026-10-31", tz="UTC")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--scale", type=float, default=1.0, help="multiplies players, nights and tournaments")
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    rng = np.random.default_rng(args.seed)
    s = args.scale

    n_scenes = max(2, round(12 * s ** 0.5))
    n_users = int(3000 * s)
    # hidden skill; queens matter about 3x as much as one drone
    q_skill = rng.normal(0, 1.0, n_users)
    d_skill = rng.normal(0, 0.35, n_users)
    queen_pref = rng.beta(0.6, 2.0, n_users)
    # a third of players almost always log in; the rest rarely
    p_login = np.where(rng.random(n_users) < 0.35, rng.uniform(0.85, 0.99, n_users), rng.uniform(0, 0.5, n_users))
    scene_of = rng.integers(0, n_scenes, n_users)
    names = [f"{rng.choice(WORDS).title()}{rng.choice(WORDS)}{i % 97}" for i in range(n_users)]
    user_ids = rng.permutation(np.arange(1000, 1000 + 3 * n_users))[:n_users]

    cabinets = []  # (cabinet id, name, scene)
    for sc in range(n_scenes):
        for c in range(int(rng.integers(2, 6))):
            cabinets.append((len(cabinets) + 1, f"scene{sc}-cab{c}", sc))
    cab_by_scene = {sc: [c for c in cabinets if c[2] == sc] for sc in range(n_scenes)}
    users_by_scene = {sc: np.flatnonzero(scene_of == sc) for sc in range(n_scenes)}

    days = int((END - START).days)
    rows = []  # game dicts, plus "_seats": 10 user indexes (pos 1..10) actually playing

    def outcome(seats: list[int]) -> bool:
        blue = 1.0 * q_skill[seats[1]] + d_skill[[seats[3], seats[5], seats[7], seats[9]]].sum()
        gold = 1.0 * q_skill[seats[0]] + d_skill[[seats[2], seats[4], seats[6], seats[8]]].sum()
        return bool(rng.random() < 1 / (1 + np.exp(-(blue - gold + 0.02))))

    def add_game(t, cab, seats, tmatch=None, bname=None, gname=None, boost=0.0):
        dur = pd.Timedelta(seconds=int(rng.integers(60, 400)))
        rows.append({"start_time": t, "end_time": t + dur, "map_name": MAPS[rng.integers(len(MAPS))],
                     "winning_team": "blue" if outcome(seats) else "gold",
                     "win_condition": WIN_CONDITIONS[rng.integers(3)], "cabinet_id": cab[0],
                     "cabinet_name": cab[1], "tournament_match_id": tmatch,
                     "blue_team": bname, "gold_team": gname, "_seats": seats, "_boost": boost})
        return t + dur + pd.Timedelta(seconds=int(rng.integers(30, 180)))

    # casual nights: each cabinet hosts about one night a week
    for cab in cabinets:
        pool = users_by_scene[cab[2]]
        if len(pool) < 12:
            continue
        for day in np.flatnonzero(rng.random(days) < 1 / 7):
            t = START + pd.Timedelta(days=int(day), hours=int(rng.integers(1, 5)))
            boost = 0.97 if rng.random() < 0.03 else 0.0  # league nights: everyone logs in
            crowd = rng.choice(pool, size=min(len(pool), int(rng.integers(10, 22))), replace=False)
            for _ in range(int(rng.integers(5, 25))):
                ten = rng.choice(crowd, 10, replace=False)
                # queens: the two with the highest queen preference (noisy)
                order = np.argsort(-(queen_pref[ten] + rng.normal(0, 0.15, 10)))
                seats = [int(ten[order[0]]), int(ten[order[1]])] + [int(u) for u in ten[order[2:]]]
                t = add_game(t, cab, seats, boost=boost)

    # tournaments
    n_tours = int(130 * s)
    teams_json, players_json, tours_rows, sheet_rows = [], [], [], []
    tmatch_id = 1
    for tid in range(1, n_tours + 1):
        sc = int(rng.integers(n_scenes))
        tday = START + pd.Timedelta(days=int(rng.integers(30, days - 5)))
        tours_rows.append({"tournament_id": tid, "name": f"Tournament {tid}", "date": f"{tday:%Y-%m-%d}"})
        n_teams = int(rng.integers(6, 20))
        boost = 0.9 if rng.random() < 0.3 else 0.0
        local = users_by_scene[sc]
        everyone = np.arange(n_users)
        cand = np.concatenate([local, rng.choice(everyone, len(local), replace=False)])
        entrants = rng.choice(np.unique(cand), size=min(len(np.unique(cand)), n_teams * 6), replace=False)
        teams = []
        for k in range(n_teams):
            size = int(rng.integers(5, 7)) if rng.random() < 0.85 else 5
            roster = entrants[k * 6: k * 6 + size]
            if len(roster) < 5:
                break
            queen = roster[np.argmax(queen_pref[roster])]
            team_id = len(teams_json) + 1
            tname = f"{rng.choice(WORDS).title()} {rng.choice(WORDS).title()} {team_id}"
            teams_json.append({"id": team_id, "name": tname, "tournament": tid})
            teams.append((team_id, tname, [int(u) for u in roster], int(queen)))
            for u in roster:
                linked = rng.random() < 0.6
                crown = "\U0001F451 " if u == queen and rng.random() < 0.3 else ""
                players_json.append({"id": len(players_json) + 1, "name": crown + names[u],
                                     "user": int(user_ids[u]) if linked else None,
                                     "team": team_id, "tournament": tid})
                sheet_rows.append((tid, tname, crown + names[u]))
        if len(teams) < 2:
            continue
        cabs = cab_by_scene[sc]
        clock = {c[0]: tday + pd.Timedelta(hours=17) for c in cabs}  # Pacific-ish start
        for _ in range(len(teams) * 3):
            a, b = rng.choice(len(teams), 2, replace=False)
            cab = cabs[int(rng.integers(len(cabs)))]
            (_, an, ar, aq), (_, bn, br, bq) = teams[a], teams[b]
            lineup = {}
            for name, roster, queen in ((an, ar, aq), (bn, br, bq)):
                drones = [u for u in roster if u != queen]
                lineup[name] = (queen, list(rng.choice(drones, 4, replace=False)))
            bname, gname = (an, bn) if rng.random() < 0.5 else (bn, an)
            for _g in range(int(rng.integers(3, 6))):
                (bqn, bd), (gqn, gd) = lineup[bname], lineup[gname]
                seats = [gqn, bqn]
                for i in range(4):
                    seats += [int(gd[i]), int(bd[i])]
                # team names in game.csv vary in case/spacing like hand-typed names
                show = lambda n: n.upper() if rng.random() < 0.05 else n  # noqa: E731
                clock[cab[0]] = add_game(clock[cab[0]], cab, seats, tmatch_id, show(bname), show(gname), boost)
            tmatch_id += 1

    # sort, assign ids, and simulate logins per cabinet with persistence
    games = pd.DataFrame(rows).sort_values(["start_time"]).reset_index(drop=True)
    games.insert(0, "id", np.arange(1, len(games) + 1) + 100000)
    ug_game, ug_pos, ug_user, ug_name = [], [], [], []
    for _, cab in games.groupby("cabinet_id", sort=False):
        logged = [None] * 10
        for gid, seats, boost in zip(cab.id.to_numpy(), cab._seats.to_numpy(), cab._boost.to_numpy()):
            for pos in range(10):
                u = seats[pos]
                if rng.random() < 1 - (1 - p_login[u]) * (1 - boost):
                    logged[pos] = u
                elif rng.random() < 0.7:
                    logged[pos] = None  # signed out / cleared
                # else: the previous login stays (stale or still-correct)
                if logged[pos] is not None:
                    ug_game.append(gid)
                    ug_pos.append(pos + 1)
                    ug_user.append(int(user_ids[logged[pos]]))
                    ug_name.append(names[logged[pos]])
    usergame = pd.DataFrame({"id": np.arange(1, len(ug_game) + 1), "game_id": ug_game, "position_id": ug_pos,
                             "user_id": ug_user, "name": ug_name})
    games = games.drop(columns=["_seats", "_boost"])
    games["tournament_match_id"] = games.tournament_match_id.astype("Int64")
    for c in ("start_time", "end_time"):
        games[c] = games[c].dt.strftime("%Y-%m-%d %H:%M:%S.%f+00:00")

    hm = args.out / "hivemind"
    hm.mkdir(parents=True, exist_ok=True)
    games.to_csv(hm / "game.csv", index=False)
    usergame.to_csv(hm / "usergame.csv", index=False)

    sh = args.out / "sheets"
    (sh / "hivemind/raw").mkdir(parents=True, exist_ok=True)
    json.dump(players_json, open(sh / "hivemind/raw/player.json", "w"))
    json.dump(teams_json, open(sh / "hivemind/raw/team.json", "w"))
    pd.DataFrame(tours_rows).to_csv(sh / "hivemind/tournaments.csv", index=False)
    index = []
    sheets = pd.DataFrame(sheet_rows, columns=["tid", "team", "player"])
    for tid, sub in sheets.groupby("tid"):
        if tid % 3:
            continue
        slug = f"t{tid}"
        year = next(r["date"][:4] for r in tours_rows if r["tournament_id"] == tid)
        d = sh / "sheets" / f"{year}-{slug}"
        d.mkdir(parents=True, exist_ok=True)
        sub[["team", "player"]].to_csv(d / "Sheet1.csv", index=False, header=False)
        index.append({"year": year, "tournament": slug, "hivemind_tournament_id": tid})
    pd.DataFrame(index, columns=["year", "tournament", "hivemind_tournament_id"]).to_csv(
        sh / "sheets_index.csv", index=False)
    print(f"{len(games)} games ({games.tournament_match_id.notna().sum()} tournament), "
          f"{len(usergame)} logins, {n_users} players, {len(teams_json)} teams -> {args.out}")


if __name__ == "__main__":
    main()
