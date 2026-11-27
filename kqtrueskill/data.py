"""Load fully logged-in Killer Queen games from HiveMind CSV exports.

Position ids (usergame.csv): odd = gold, even = blue; 1 = gold queen,
2 = blue queen, 3-10 = drones.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import pandas as pd

DEFAULT_DATA_DIR = Path.home() / "projects/KQ_hivemind_data/unfiltered_partitioned"

BLUE_QUEEN, GOLD_QUEEN = 2, 1
BLUE_DRONES = (4, 6, 8, 10)
GOLD_DRONES = (3, 5, 7, 9)


@dataclass(frozen=True)
class Team:
    queen: int
    drones: tuple[int, ...]

    def members(self) -> list[tuple[int, str]]:
        """(user_id, role) pairs; role is 'queen' or 'drone'."""
        return [(self.queen, "queen")] + [(d, "drone") for d in self.drones]


@dataclass(frozen=True)
class Game:
    id: int
    start: pd.Timestamp
    end: pd.Timestamp
    map: str
    win_condition: str
    blue_won: bool
    cabinet: str
    tournament_match_id: int | None
    blue: Team
    gold: Team

    @property
    def duration_s(self) -> float:
        return (self.end - self.start).total_seconds()

    @property
    def session(self) -> str:
        """Cabinet + Pacific calendar day; the block unit for bootstrapping."""
        day = self.start.tz_convert("America/Los_Angeles").date()
        return f"{self.cabinet}:{day}"


def load_games(data_dir: Path = DEFAULT_DATA_DIR, min_logins: int = 10) -> list[Game]:
    """Games with at least `min_logins` distinct logged-in positions, sorted by start time.

    Only min_logins=10 is supported for now: every slot must have a user_id.
    Games where one user occupies two positions are dropped.
    """
    if min_logins != 10:
        raise NotImplementedError("anonymous slots are not modelled yet")
    ug = pd.read_csv(data_dir / "usergame.csv", usecols=["game_id", "position_id", "user_id"])
    ug = ug.dropna(subset=["user_id"])
    ug["user_id"] = ug["user_id"].astype(int)
    ug = ug.drop_duplicates(["game_id", "position_id"])
    per_game = ug.groupby("game_id").agg(n_pos=("position_id", "nunique"), n_users=("user_id", "nunique"))
    full = per_game.index[(per_game.n_pos == 10) & (per_game.n_users == 10)]

    g = pd.read_csv(data_dir / "game.csv")
    g = g[g.id.isin(full) & g.winning_team.isin(["blue", "gold"])].copy()
    for col in ("start_time", "end_time"):
        g[col] = pd.to_datetime(g[col], utc=True, format="mixed")
    g = g.sort_values(["start_time", "id"])

    seats = ug[ug.game_id.isin(g.id)].set_index(["game_id", "position_id"]).user_id.to_dict()
    games = []
    for r in g.itertuples(index=False):
        s = lambda p: seats[(r.id, p)]  # noqa: E731
        games.append(Game(
            id=int(r.id),
            start=r.start_time,
            end=r.end_time,
            map=r.map_name,
            win_condition=r.win_condition,
            blue_won=r.winning_team == "blue",
            cabinet=r.cabinet_name,
            tournament_match_id=None if pd.isna(r.tournament_match_id) else int(r.tournament_match_id),
            blue=Team(s(BLUE_QUEEN), tuple(s(p) for p in BLUE_DRONES)),
            gold=Team(s(GOLD_QUEEN), tuple(s(p) for p in GOLD_DRONES)),
        ))
    return games
