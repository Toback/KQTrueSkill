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

    Vectorized: per (cabinet, position), logins in (start time, id) order split into runs
    where the user changes or the seat sat idle more than `max_gap`; a login is stale when
    its side has a team name other than the first team name seen in its run.
    """
    ug = usergame.dropna(subset=["user_id"])
    # one login per seat; a repeated (game, position) keeps its last row, as dict() would
    ug = ug.drop_duplicates(["game_id", "position_id"], keep="last")
    g = game[["id", "cabinet_id", "start_time", "blue_team", "gold_team"]].dropna(subset=["cabinet_id"])
    g = g.assign(t=pd.to_datetime(g.start_time, utc=True, format="mixed"))
    x = ug[["game_id", "position_id", "user_id"]].merge(
        g[["id", "cabinet_id", "t", "blue_team", "gold_team"]], left_on="game_id", right_on="id")
    if x.empty:
        return set()
    x = x[x.position_id.between(1, 10)]
    team = x.blue_team.where(x.position_id % 2 == 0, x.gold_team)
    team = team.where(team.isna(), team.astype(str).str.strip().str.lower())
    x = x.assign(team=team, user_id=x.user_id.astype("int64"))
    x = x.sort_values(["cabinet_id", "position_id", "t", "game_id"], kind="mergesort")
    seat = x.cabinet_id.ne(x.cabinet_id.shift()) | x.position_id.ne(x.position_id.shift())
    new_run = seat | x.user_id.ne(x.user_id.shift()) | (x.t - x.t.shift() > max_gap)
    run = new_run.cumsum()
    origin = x.team.groupby(run).transform("first")  # first non-null team name in the run
    stale = x.team.notna() & origin.notna() & x.team.ne(origin)
    hit = x[stale.to_numpy()]
    return set(zip(hit.game_id.astype(int).tolist(), hit.position_id.astype(int).tolist()))


def drop_stale(usergame: pd.DataFrame, game: pd.DataFrame) -> pd.DataFrame:
    """`usergame` without the logins that `stale_logins` flags."""
    stale = stale_logins(usergame, game)
    if not stale:
        return usergame
    keys = pd.MultiIndex.from_arrays([usergame.game_id, usergame.position_id])
    return usergame[~keys.isin(pd.MultiIndex.from_tuples(sorted(stale)))]
