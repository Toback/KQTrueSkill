"""A player's scene from where they play at home, to catch stale HiveMind scenes.

HiveMind's scene is whatever the player picked on their profile, and people move without
changing it. Where they play week to week is better evidence. Travel is left out: an event
whose players come from TRAVEL_SCENES+ scenes (a major, roughly) says nothing about home.
The rest is placed by scene: a tournament at its host's scene, a casual game at its cabinet's
scene (the scene most of the cabinet's casual players claim, by distinct player-days). A
player's home is the scene they played in on the most distinct days in the past WINDOW_DAYS;
a clear home (MIN_DAYS+ days and MIN_SHARE+ of their days) that differs from their HiveMind
scene replaces it, and fills in a missing one.
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Iterable

# HiveMind tournament scene (the host's URL slug) -> the player scene code
HOST_SCENE = {"kqpdx": "PDX", "fpkql": "DFW", "dfw": "DFW", "nyc": "NYC", "bmore": "BMOR", "mpls": "MPLS",
              "sf": "SF", "slc": "SLC", "chi": "CHI", "sea": "SEA", "cha": "CHA", "sfl": "SFL", "indy": "INDY",
              "phil": "PHL", "jax": "JAX", "mke": "MKE", "dc": "DC", "clt": "CLT", "stl": "STL"}
WINDOW_DAYS = 730   # the past two years of each player's games
TRAVEL_SCENES = 5   # an event drawing players from this many scenes is travel, not home play
MIN_DAYS = 10       # a home needs this many distinct days of home play in the window...
MIN_SHARE = 0.6     # ...and this share of their home-play days
MIN_CAB_DAYS = 20   # a cabinet needs this many casual player-days with a claimed scene to get one


@dataclass
class Play:
    day: date
    ids: list[int]
    cabinet: str
    event: str = ""  # tournament name, "" for casual play
    host: str = ""   # tournament host's HiveMind slug


def play_scenes(games: Iterable[Play], hm_scene: dict[int, str], end: date | None = None
                ) -> tuple[dict[int, str], dict[int, dict]]:
    """Returns (scene per player id with stale HiveMind scenes replaced; why, per changed player:
    hivemind scene, home, days there, home-play days in the window)."""
    games = [g for g in games if g.cabinet and not g.cabinet.startswith("legacy:")]
    if not games:
        return dict(hm_scene), {}
    end = end or max(g.day for g in games)
    games = [g for g in games if g.day >= end - timedelta(days=WINDOW_DAYS)]
    field = defaultdict(set)
    for g in games:
        if g.event:
            field[g.event] |= {hm_scene[u] for u in g.ids if hm_scene.get(u)}
    travel = {ev for ev, sc in field.items() if len(sc) >= TRAVEL_SCENES}

    votes: dict[str, Counter] = defaultdict(Counter)
    seen = set()
    for g in games:
        if not g.event:
            for u in g.ids:
                if hm_scene.get(u) and (u, g.cabinet, g.day) not in seen:
                    seen.add((u, g.cabinet, g.day))
                    votes[g.cabinet][hm_scene[u]] += 1
    cab_scene = {c: v.most_common(1)[0][0] for c, v in votes.items() if sum(v.values()) >= MIN_CAB_DAYS}

    days: dict = defaultdict(lambda: defaultdict(set))  # player -> scene -> days of home play there
    for g in games:
        if g.event in travel:
            continue
        where = HOST_SCENE.get(g.host) if g.event else cab_scene.get(g.cabinet)
        if where:
            for u in g.ids:
                days[u][where].add(g.day)
    scene, why = dict(hm_scene), {}
    for u, by in days.items():
        total = len(set().union(*by.values()))
        home, n = max(((s, len(d)) for s, d in by.items()), key=lambda x: x[1])
        if n >= MIN_DAYS and n >= MIN_SHARE * total and home != hm_scene.get(u):
            scene[u] = home
            why[u] = {"hivemind": hm_scene.get(u, ""), "home": home, "days": n, "home_play_days": total}
    return scene, why
