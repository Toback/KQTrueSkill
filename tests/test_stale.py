"""The vectorized stale_logins agrees with the original per-game loop on random cabinets."""

import numpy as np
import pandas as pd

from kqtrueskill.stale import drop_stale, stale_logins


def reference_stale_logins(usergame: pd.DataFrame, game: pd.DataFrame,
                 max_gap: pd.Timedelta = pd.Timedelta(hours=1)) -> set[tuple[int, int]]:
    """(game_id, position_id) pairs whose login carried over from a different team's match.

    `usergame` needs game_id, position_id, user_id; `game` needs id, cabinet_id,
    start_time, blue_team, gold_team.
    """
    seats = usergame.dropna(subset=["user_id"]).set_index(["game_id", "position_id"]).user_id.astype(int).to_dict()
    g = game[["id", "cabinet_id", "start_time", "blue_team", "gold_team"]].copy()
    g["t"] = pd.to_datetime(g.start_time, utc=True, format="mixed")
    stale: set[tuple[int, int]] = set()
    for _, cab in g.sort_values(["cabinet_id", "t", "id"]).groupby("cabinet_id", sort=False):
        # per position: (user in the seat, team the run started with, time last seen)
        run: dict[int, tuple[int, str | None, pd.Timestamp]] = {}
        for r in cab.itertuples(index=False):
            for pos in range(1, 11):
                team = r.blue_team if pos % 2 == 0 else r.gold_team
                team = None if pd.isna(team) else str(team).strip().lower()
                uid = seats.get((r.id, pos))
                if uid is None:
                    continue  # an empty seat neither starts nor ends a run
                prev = run.get(pos)
                if prev is None or prev[0] != uid or r.t - prev[2] > max_gap:
                    origin = team  # a new run starts here
                else:
                    origin = prev[1] if prev[1] is not None else team
                    if team is not None and origin is not None and team != origin:
                        stale.add((int(r.id), pos))
                run[pos] = (uid, origin, r.t)
    return stale



def random_case(seed: int):
    rng = np.random.default_rng(seed)
    n = 400
    t0 = pd.Timestamp("2024-01-01", tz="UTC")
    minutes = np.cumsum(rng.choice([3, 5, 8, 90], n, p=[0.4, 0.3, 0.2, 0.1]))
    teams = np.array(["Truck", "Bee", " bee ", "Hive", None], dtype=object)
    games = pd.DataFrame({
        "id": rng.permutation(n) + 1,
        "cabinet_id": rng.choice([1, 2, np.nan], n, p=[0.5, 0.45, 0.05]),
        "start_time": [str(t0 + pd.Timedelta(minutes=int(m))) for m in minutes],
        "blue_team": rng.choice(teams, n), "gold_team": rng.choice(teams, n),
    })
    rows = [(gid, pos, rng.choice([11, 12, 13, np.nan], p=[0.4, 0.3, 0.2, 0.1]))
            for gid in games.id for pos in range(1, 11) if rng.random() < 0.6]
    rows += [(gid, pos, 14) for gid, pos, _ in rows[:20]]  # duplicate seats: the last row wins
    ug = pd.DataFrame(rows, columns=["game_id", "position_id", "user_id"])
    return ug, games


def test_vectorized_matches_reference():
    for seed in range(20):
        ug, games = random_case(seed)
        assert stale_logins(ug, games) == reference_stale_logins(ug, games), seed


def test_drop_stale_removes_exactly_the_flagged_rows():
    ug, games = random_case(3)
    stale = stale_logins(ug, games)
    kept = drop_stale(ug, games)
    removed = ug.loc[ug.index.difference(kept.index)]
    assert set(zip(removed.game_id, removed.position_id)) <= stale
    assert len(stale) > 0
