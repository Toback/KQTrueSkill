"""Detect logins left over from a previous tournament match on the same cabinet.

A player who doesn't sign out stays credited with their seat in the cabinet's
next games. In tournament play that shows up as the same user in the same
position while that side's team name changes: players don't switch teams
between matches, so the login after the change is someone else playing.

Each run of one user in one seat is tied to the team it started with (the first
game of the run that has a team name). Games in the run where that side is
another team are stale; if the original team comes back, they're not. A game
with nobody recorded in the seat doesn't end the run, since cabinets sometimes
drop a login for one game and then credit it again; another user signing in, or
a gap of more than `max_gap` with the seat empty, does.
"""

from __future__ import annotations

import pandas as pd


def stale_logins(usergame: pd.DataFrame, game: pd.DataFrame,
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


def drop_stale(usergame: pd.DataFrame, game: pd.DataFrame) -> pd.DataFrame:
    """`usergame` without the logins that `stale_logins` flags."""
    stale = stale_logins(usergame, game)
    keys = pd.MultiIndex.from_arrays([usergame.game_id, usergame.position_id])
    return usergame[~keys.isin(list(stale))]
