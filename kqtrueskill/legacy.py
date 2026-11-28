"""Tournament results from the 2016-2020 KQTrueSkill project (old/KQTrueSkill/datasets).

Those datasets predate HiveMind. Each has a roster file (tournament, team, player, scene)
and a match file (tournament, bracket, team 1, team 2, team 1 wins, team 2 wins, time):
results are per match, not per game, and say nothing about sides, maps or who queened.

`load_legacy_matches` reads them as the old KQTrueSkill.py did (a blank team cell
continues the previous team; a blank player is an unknown member) and checks that every
match names rostered teams.
"""

from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from .tournament import norm_name

LEGACY_DIR = Path(__file__).resolve().parents[1] / "old" / "KQTrueSkill" / "datasets"
# the datasets KQTrueSkill.process_approved_datasets ingests (unused.csv is left out)
DATASETS = [
    ("2019 Players.csv", "2019 game results.csv"),
    ("SF-PDX-SEA-LA Players.csv", "SF-PDX-SEA-LA game results.csv"),
    ("BB Players.csv", "BB game results.csv"),
    ("CC Players.csv", "CC game results.csv"),
    ("Midwest players.csv", "Midwest game results.csv"),
    ("Coronation players.csv", "Coronation game results.csv"),
]


@dataclass(frozen=True)
class LegacyMatch:
    tournament: str
    bracket: str
    time: pd.Timestamp
    team1: str
    team2: str
    wins1: int
    wins2: int
    roster1: tuple[str | None, ...]  # player names; None for a member the team sheet doesn't name
    roster2: tuple[str | None, ...]


def _read_rosters(path: Path) -> dict[tuple[str, str], list[str | None]]:
    """(tournament, normalized team) -> player names in sheet order."""
    teams: dict[tuple[str, str], list[str | None]] = {}
    last_team = None
    with open(path, newline="", encoding="utf-8-sig") as f:
        rows = csv.reader(f)
        next(rows)
        for row in rows:
            if not row or not any(c.strip() for c in row):
                continue
            tournament, team, player = row[0].strip(), row[1], row[2].strip() if len(row) > 2 else ""
            if not team.strip():
                team = last_team
            last_team = team
            teams.setdefault((tournament, norm_name(team)), []).append(player or None)
    return teams


def load_legacy_matches(data_dir: Path = LEGACY_DIR) -> list[LegacyMatch]:
    """Every match of the approved datasets, in time order."""
    matches = []
    errors = []
    for players_file, results_file in DATASETS:
        rosters = _read_rosters(data_dir / players_file)
        with open(data_dir / results_file, newline="", encoding="utf-8-sig") as f:
            rows = csv.reader(f)
            next(rows)
            for row in rows:
                if not row or not any(c.strip() for c in row):
                    continue
                tournament, bracket, t1, t2, w1, w2, time = (c.strip() for c in row[:7])
                r1 = rosters.get((tournament, norm_name(t1)))
                r2 = rosters.get((tournament, norm_name(t2)))
                if r1 is None or r2 is None:
                    errors.append(f"{results_file}: {tournament} {t1!r} vs {t2!r}: team not on a roster")
                    continue
                matches.append(LegacyMatch(tournament, bracket, pd.Timestamp(time).tz_convert("UTC"),
                                           t1, t2, int(w1), int(w2), tuple(r1), tuple(r2)))
    if errors:
        raise ValueError("\n".join(errors))
    return sorted(matches, key=lambda m: m.time)


# ------------------------------------------------------------------ as rated games

LEGACY_ID_BASE = -5 * 10**11      # pseudo user ids for names with no HiveMind account (not anonymous)
LEGACY_ANON_BASE = -3 * 10**12    # unnamed team-sheet members, unique per match side (is_anonymous)
LEGACY_GAME_ID_BASE = 9 * 10**9


@dataclass
class LegacyStats:
    matches: int = 0
    games: int = 0
    kept_games: int = 0
    players: int = 0
    linked_players: int = 0  # names matched to exactly one HiveMind user
    queen_source: Counter = field(default_factory=Counter)
    dropped: Counter = field(default_factory=Counter)


def hivemind_names(data_dir, sheets_dir) -> dict[str, set[int]]:
    """normalized name -> HiveMind user ids, from login names and linked roster entries."""
    import json
    from collections import defaultdict

    from .data import read_hivemind
    out: dict[str, set[int]] = defaultdict(set)
    ug = read_hivemind("usergame.csv", data_dir, usecols=["user_id", "name"]).dropna()
    for uid, name in ug.drop_duplicates().itertuples(index=False):
        out[norm_name(name)].add(int(uid))
    player_json = Path(sheets_dir) / "hivemind/raw/player.json"
    if player_json.exists():
        for p in json.load(open(player_json)):
            if p["user"] and p["name"]:
                out[norm_name(p["name"])].add(int(p["user"]))
    return out


def queen_history(data_dir) -> tuple[Counter, Counter]:
    """(queen logins, all logins) per HiveMind user, stale logins removed."""
    from .data import BLUE_QUEEN, GOLD_QUEEN, read_hivemind
    from .stale import drop_stale
    g = read_hivemind("game.csv", data_dir)
    ug = read_hivemind("usergame.csv", data_dir, usecols=["game_id", "position_id", "user_id"])
    ug = drop_stale(ug.dropna(subset=["user_id"]), g)
    uid = ug.user_id.astype("int64")
    return Counter(uid[ug.position_id.isin([BLUE_QUEEN, GOLD_QUEEN])].tolist()), Counter(uid.tolist())


def load_legacy_games(data_dir=None, sheets_dir=None, legacy_dir: Path = LEGACY_DIR,
                      min_queen_games: int = 3, min_queen_share: float = 0.5):
    """Legacy matches expanded into Games, for warming ratings before HiveMind starts.

    Players are linked to a HiveMind user when their normalized name (or a
    data/player_aliases.csv row without a tournament) names exactly one; otherwise they
    get one pseudo id per normalized name, since the old datasets already normalized
    names across tournaments. The queen of a side is the one roster member whose
    HiveMind history is mostly queen (>= `min_queen_share` of >= `min_queen_games`
    queen logins); sides with no such member, or with subs, are dropped.

    A match won 3-1 becomes four games in alternating order (W L W W), with sides
    alternating; the map is "legacy" so per-map side terms keep them apart.
    """
    from .data import DEFAULT_DATA_DIR, Game, Team
    from .tournament import DEFAULT_SHEETS_DIR, _player_aliases

    data_dir = Path(data_dir or DEFAULT_DATA_DIR)
    sheets_dir = Path(sheets_dir or DEFAULT_SHEETS_DIR)
    matches = load_legacy_matches(legacy_dir)
    names = hivemind_names(data_dir, sheets_dir) if (data_dir / "usergame.csv").exists() else {}
    qg, lg = queen_history(data_dir) if (data_dir / "game.csv").exists() else (Counter(), Counter())
    aliases = {k: v for (k, t), v in _player_aliases().items() if t is None}
    all_names = sorted({norm_name(p) for m in matches for r in (m.roster1, m.roster2) for p in r if p})
    pseudo = {n: LEGACY_ID_BASE - i for i, n in enumerate(all_names)}

    def ident(name: str) -> int:
        key = norm_name(name)
        if key in aliases:
            return aliases[key]
        cands = names.get(key, set())
        return next(iter(cands)) if len(cands) == 1 else pseudo[key]

    stats = LegacyStats(matches=len(matches))
    ids = {n: ident(n) for n in all_names}
    stats.players = len(ids)
    stats.linked_players = sum(u > LEGACY_ID_BASE for u in ids.values())

    def side(roster, anon_base) -> tuple[Team | None, str]:
        members = [ids[norm_name(p)] if p else anon_base - i for i, p in enumerate(roster)]
        if len(members) != 5:
            return None, "roster not 5 players"
        cands = [u for u in members if qg[u] >= min_queen_games and qg[u] >= min_queen_share * lg[u]]
        if len(cands) != 1:
            return None, "queen unknown" if not cands else "two queens"
        q = cands[0]
        return Team(q, tuple(u for u in members if u != q)), ""

    games = []
    for k, m in enumerate(matches):
        stats.games += m.wins1 + m.wins2
        t1, why1 = side(m.roster1, LEGACY_ANON_BASE - k * 100)
        t2, why2 = side(m.roster2, LEGACY_ANON_BASE - k * 100 - 50)
        if t1 is None or t2 is None:
            for why in (why1, why2):
                if why:
                    stats.dropped[why] += 1
            continue
        stats.queen_source["queen history"] += 2
        # spread each team's wins evenly through the match
        n = m.wins1 + m.wins2
        order = sorted([(i + 0.5) / m.wins1 for i in range(m.wins1)] if m.wins1 else [])
        results = sorted([(x, True) for x in order] + [((i + 0.5) / m.wins2, False) for i in range(m.wins2)])
        for j, (_, t1_won) in enumerate(results):
            t1_blue = j % 2 == 0
            start = m.time + pd.Timedelta(seconds=j)
            games.append(Game(
                id=LEGACY_GAME_ID_BASE + k * 16 + j, start=start, end=start, map="legacy",
                win_condition="", blue_won=t1_won == t1_blue, cabinet=f"legacy:{m.tournament}",
                tournament_match_id=None, blue=t1 if t1_blue else t2, gold=t2 if t1_blue else t1,
                source="legacy", blue_team_name=m.team1 if t1_blue else m.team2,
                gold_team_name=m.team2 if t1_blue else m.team1))
        assert len(results) == n
    stats.kept_games = len(games)
    return games, stats
