"""Who was each team's first speed warrior, from game event logs (results/seat_roles.parquet,
written by scripts/seat_roles.py, through the end of the event export).

The first speed warrior is the drone seat that first held speed and wings at once. A seat
maps to a player only through a login at that position, so in inferred tournament games it
is known only when that drone signed in.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pandas as pd

from .data import Game, read_hivemind

SEAT_ROLES = Path(__file__).resolve().parents[1] / "results/seat_roles.parquet"


def first_sw_users() -> dict[int, frozenset[int]]:
    """game id -> user ids of the first speed warrior(s), one per team at most (ties: both)."""
    if not SEAT_ROLES.exists():
        return {}
    sr = pd.read_parquet(SEAT_ROLES, columns=["game_id", "position_id", "first_sw_s"]).dropna(subset=["first_sw_s"])
    sr["team"] = sr.position_id % 2
    sr = sr[sr.first_sw_s == sr.groupby(["game_id", "team"]).first_sw_s.transform("min")]
    ug = read_hivemind("usergame.csv", usecols=["game_id", "position_id", "user_id"]).dropna(subset=["user_id"])
    sr = sr.merge(ug.drop_duplicates(["game_id", "position_id"]), on=["game_id", "position_id"])
    return {int(g): frozenset(int(u) for u in d.user_id) for g, d in sr.groupby("game_id")}


def with_first_sw(games: list[Game]) -> list[Game]:
    """Games with Game.first_sw set where the event log names a first speed warrior on the drones."""
    fsw = first_sw_users()
    out = []
    for g in games:
        us = fsw.get(g.id)
        if us:
            us = frozenset(u for u in us if u in g.blue.drones or u in g.gold.drones)
        out.append(replace(g, first_sw=us) if us else g)
    return out
