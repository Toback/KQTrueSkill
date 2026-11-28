"""The production rating stream: HiveMind 10-login games, inferred tournament games, and
(by default) pre-HiveMind games from the old spreadsheets, in time order."""

from __future__ import annotations

from .data import Game, load_games
from .legacy import load_legacy_games
from .tournament import InferenceStats, load_tournament_games


def load_stream(legacy: bool = True) -> tuple[list[Game], InferenceStats]:
    hm = load_games()
    tourn, stats = load_tournament_games()
    ids = {g.id for g in hm}
    games = hm + [g for g in tourn if g.id not in ids] + (load_legacy_games() if legacy else [])
    return sorted(games, key=lambda g: (g.start, g.id)), stats
