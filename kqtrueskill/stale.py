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

GAME_COLUMNS = ["id", "cabinet_id", "start_time", "blue_team", "gold_team"]  # what stale_logins reads from game.csv


def stale_logins(usergame: pd.DataFrame, game: pd.DataFrame,
                 max_gap: pd.Timedelta = pd.Timedelta(hours=1)) -> set[tuple[int, int]]:
    """(game_id, position_id) pairs whose login carried over from a different team's match.

    `usergame` needs game_id, position_id, user_id; `game` needs id, cabinet_id,
    start_time, blue_team, gold_team. With a (game, position) listed twice, the last login counts.
    """
    seats = (usergame.dropna(subset=["user_id"]).drop_duplicates(["game_id", "position_id"], keep="last")
             .loc[lambda d: d.position_id.between(1, 10), ["game_id", "position_id", "user_id"]])
    g = game[["id", "cabinet_id", "start_time", "blue_team", "gold_team"]].dropna(subset=["cabinet_id"])
    g = g.assign(t=pd.to_datetime(g.start_time, utc=True, format="mixed"))
    norm = lambda col: col.map({x: str(x).strip().lower() for x in col.dropna().unique()})  # noqa: E731
    g = g.assign(blue_team=norm(g.blue_team), gold_team=norm(g.gold_team))
    # one row per filled seat, in seat order within each cabinet (empty seats are skipped)
    d = g.merge(seats, left_on="id", right_on="game_id").sort_values(
        ["cabinet_id", "position_id", "t", "id"], kind="stable")
    d["team"] = d.gold_team.where(d.position_id % 2 == 1, d.blue_team)
    d["user_id"] = d.user_id.astype(int)
    same_seat = (d.cabinet_id == d.cabinet_id.shift()) & (d.position_id == d.position_id.shift())
    # a run of one user in one seat ends when someone else signs in or after max_gap away
    new_run = ~same_seat | (d.user_id != d.user_id.shift()) | (d.t - d.t.shift() > max_gap)
    # the run is tied to the first team it sees; later games of the run for another team are stale
    origin = d.team.groupby(new_run.cumsum()).transform("first")
    stale = d[d.team.notna() & origin.notna() & (d.team != origin)]
    return set(zip(stale.id.astype(int), stale.position_id.astype(int)))


def drop_stale(usergame: pd.DataFrame, game: pd.DataFrame, after: int | None = None) -> pd.DataFrame:
    """`usergame` without the logins that `stale_logins` flags, in games with id > `after` if given
    (earlier games' logins are already clean, as in the slim snapshot)."""
    stale = stale_logins(usergame, game)
    if after is not None:
        stale = {k for k in stale if k[0] > after}
    keys = pd.MultiIndex.from_arrays([usergame.game_id, usergame.position_id])
    return usergame[~keys.isin(list(stale))]
