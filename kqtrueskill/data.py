"""Load fully logged-in Killer Queen games from HiveMind CSV exports.

Position ids (usergame.csv): odd = gold, even = blue; 1 = gold queen,
2 = blue queen, 3-10 = drones.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

from .stale import drop_stale

# KQ_DATA_DIR overrides, e.g. to point at synthetic data from scripts/make_synthetic_data.py
DEFAULT_DATA_DIR = Path(os.environ.get("KQ_DATA_DIR") or Path.home() / "projects/KQ_hivemind_data/unfiltered_partitioned")
# games fetched from the HiveMind API after the export ends (scripts/build_api_games.py)
SUPPLEMENT_DIR = Path(__file__).resolve().parents[1] / "data" / "hivemind_api"


def read_hivemind(name: str, data_dir: Path = DEFAULT_DATA_DIR, **kwargs) -> pd.DataFrame:
    """game.csv or usergame.csv: the HiveMind export plus the API supplement, if built.

    Rows whose `id` is already in the export are dropped from the supplement.
    """
    df = pd.read_csv(data_dir / name, **kwargs)
    sup = SUPPLEMENT_DIR / name
    if data_dir == DEFAULT_DATA_DIR and sup.exists():
        extra = pd.read_csv(sup, **kwargs)
        if "id" in df.columns and "id" in extra.columns:
            extra = extra[~extra.id.isin(df.id)]
        df = pd.concat([df, extra], ignore_index=True)
    if "user_id" in df.columns:
        merges = account_merges()
        if merges:
            df["user_id"] = df.user_id.replace(merges)
    return df


ACCOUNT_MERGES = Path(__file__).resolve().parents[1] / "data" / "account_merges.csv"


def account_merges() -> dict[int, int]:
    """Second HiveMind accounts of one person (data/account_merges.csv): alias user id -> user id."""
    if not ACCOUNT_MERGES.exists():
        return {}
    m = pd.read_csv(ACCOUNT_MERGES)
    return dict(zip(m.alias_user_id.astype(int), m.user_id.astype(int)))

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
    source: str = "hm"  # "hm": all 10 seats logged in; "tournament": lineup inferred from rosters
    blue_team_name: str = ""  # tournament team names, when the game was part of a tournament match
    gold_team_name: str = ""

    @property
    def duration_s(self) -> float:
        return (self.end - self.start).total_seconds()

    @property
    def session(self) -> str:
        """Cabinet + Pacific calendar day; the block unit for bootstrapping."""
        day = self.start.tz_convert("America/Los_Angeles").date()
        return f"{self.cabinet}:{day}"


def hivemind_inputs(data_dir: Path) -> list[Path]:
    """Files read_hivemind reads for game.csv and usergame.csv (cache key inputs)."""
    return [data_dir / "game.csv", data_dir / "usergame.csv", SUPPLEMENT_DIR / "game.csv",
            SUPPLEMENT_DIR / "usergame.csv", ACCOUNT_MERGES]


def load_games(data_dir: Path = DEFAULT_DATA_DIR, min_logins: int = 10) -> list[Game]:
    """Games with at least `min_logins` distinct logged-in positions, sorted by start time.

    Cached on disk by input file stamps (see cache.py; KQ_CACHE=0 bypasses).
    """
    from .cache import cached
    return cached("load_games", hivemind_inputs(Path(data_dir)),
                  lambda: _load_games(Path(data_dir), min_logins),
                  extra=(str(data_dir), str(DEFAULT_DATA_DIR), min_logins))


def _load_games(data_dir: Path = DEFAULT_DATA_DIR, min_logins: int = 10) -> list[Game]:
    """Games with at least `min_logins` distinct logged-in positions, sorted by start time.

    Only min_logins=10 is supported for now: every slot must have a user_id.
    Games where one user occupies two positions are dropped, and so are logins left
    over from a previous tournament match on the cabinet (see stale.py).
    """
    if min_logins != 10:
        raise NotImplementedError("anonymous slots are not modelled yet")
    g = read_hivemind("game.csv", data_dir)
    ug = read_hivemind("usergame.csv", data_dir, usecols=["game_id", "position_id", "user_id"])
    ug = drop_stale(ug.dropna(subset=["user_id"]), g)
    ug["user_id"] = ug["user_id"].astype(int)
    ug = ug.drop_duplicates(["game_id", "position_id"])
    per_game = ug.groupby("game_id").agg(n_pos=("position_id", "nunique"), n_users=("user_id", "nunique"))
    full = per_game.index[(per_game.n_pos == 10) & (per_game.n_users == 10)]

    g = g[g.id.isin(full) & g.winning_team.isin(["blue", "gold"])].copy()
    for col in ("start_time", "end_time"):
        g[col] = pd.to_datetime(g[col], utc=True, format="mixed")
    g = g.sort_values(["start_time", "id"])

    sub = ug[ug.game_id.isin(g.id)]
    seats = dict(zip(zip(sub.game_id.tolist(), sub.position_id.tolist()), sub.user_id.tolist()))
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
            blue_team_name="" if pd.isna(r.blue_team) else str(r.blue_team),
            gold_team_name="" if pd.isna(r.gold_team) else str(r.gold_team),
        ))
    return games
