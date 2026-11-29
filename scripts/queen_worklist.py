"""Worklist of top-3 tournament teams whose queen we can't identify, most games missed first.

For every top-3 placement (kq_tournament_sheets/challonge/placements.csv), finds the
HiveMind team, counts its games, how many made it into the ratings, and how many were
dropped because its own queen is unknown. Lists its roster with each member's queen
logins, so whoever knows the event can name the queen in data/known_queens.csv.

Writes results/queen_worklist.csv (sorted by games missed) and prints the top of it,
plus the players who appear on the most unresolved top-3 teams.

    python scripts/queen_worklist.py
"""

from __future__ import annotations

import sys
from collections import Counter
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import load_games  # noqa: E402
from kqtrueskill.hivemind import login_counters  # noqa: E402
from kqtrueskill.tournament import (DEFAULT_SHEETS_DIR, _load_rosters, display_names,  # noqa: E402
                                    load_tournament_games, norm_name)


def main() -> None:
    rosters = _load_rosters(DEFAULT_SHEETS_DIR)
    queen_logins, all_logins = login_counters()  # over all of HiveMind
    names = display_names()[0]

    hm = {g.id: g for g in load_games()}
    tourn, stats = load_tournament_games()
    used = dict(hm)
    used.update({g.id: g for g in tourn if g.id not in used})

    games_of: dict[int, list[int]] = {}
    for gid, (bt, gt) in stats.teams_of.items():
        games_of.setdefault(bt, []).append(gid)
        games_of.setdefault(gt, []).append(gid)

    placements = pd.read_csv(DEFAULT_SHEETS_DIR / "challonge" / "placements.csv")
    data_end = max(g.start for g in used.values()).strftime("%Y-%m-%d")
    placements = placements[placements.date.astype(str) <= data_end]

    rows = []
    for p in placements.itertuples():
        team = rosters.team_ids.get((int(p.tournament_id), norm_name(p.team)))
        if team is None:
            rows.append({"missed": None, "tournament_id": p.tournament_id, "tournament": p.tournament,
                         "date": p.date, "place": p.place, "team": p.team, "status": "team not in HiveMind rosters"})
            continue
        gids = games_of.get(team, [])
        kept = [g for g in gids if g in used]
        own = [why for g in gids for t, why in stats.dropped_games.get(g, []) if t == team]
        missed = sum(w == "queen unknown" for w in own)
        if not rosters.roster.get(team):  # no roster: every own-side drop is a lineup we can't build
            missed = 0
        queens = Counter()
        for g in kept:
            gm = used[g]
            side = gm.blue if stats.teams_of[g][0] == team else gm.gold
            queens[side.queen] += 1
        members = list(dict.fromkeys(rosters.roster.get(team, [])))
        known = rosters.known_queens.get(team)
        # weak hint only: the member with the highest share of queen logins (3+ queen games)
        cands = sorted((u for u in members if queen_logins[u] >= 3),
                       key=lambda u: -queen_logins[u] / all_logins[u])
        never = [names.get(u, u) for u in members if all_logins[u] == 0]
        rows.append({
            "missed": missed, "tournament_id": p.tournament_id, "tournament": p.tournament, "date": p.date,
            "place": p.place, "team": p.team, "games": len(gids), "rated": len(kept),
            "other_drops": len(own) - missed,
            "status": ("known queen" if known else "queen unknown" if missed else
                       "no roster" if not members and len(kept) < len(gids) else
                       "ok" if len(kept) == len(gids) else "other drops"),
            "suggested_queen (weak)": (f"{names.get(cands[0], cands[0])} ({queen_logins[cands[0]]}/{all_logins[cands[0]]})"
                                       if cands else ""),
            "never_logged_in": "; ".join(map(str, never)),
            "queens_in_rated_games": "; ".join(f"{names.get(q, q)} ({n})" for q, n in queens.most_common()),
            "roster (queen logins / logins)": "; ".join(
                f"{names.get(u, u)} ({queen_logins[u]}/{all_logins[u]})" for u in members),
            "roster_ids": " ".join(str(u) for u in members),
            "queen_user_id": "", "queen": "",
        })

    df = pd.DataFrame(rows).sort_values(["missed", "date"], ascending=[False, False])
    out = Path("results/queen_worklist.csv")
    df.to_csv(out, index=False)
    todo = df[df.status == "queen unknown"]
    print(f"{len(df)} top-3 placements up to {data_end}: {(df.status == 'ok').sum()} ok, "
          f"{len(todo)} with an unknown queen ({int(todo.missed.sum())} games missed), "
          f"{(df.status == 'known queen').sum()} known, {(df.status == 'no roster').sum()} with no roster, "
          f"{(df.status == 'other drops').sum()} losing games to subs or the opponent, "
          f"{(df.status == 'team not in HiveMind rosters').sum()} not in rosters")
    with pd.option_context("display.max_colwidth", 70, "display.width", 250):
        print(todo.head(25)[["missed", "date", "tournament", "place", "team", "suggested_queen (weak)",
                             "never_logged_in"]].to_string(index=False))

    # players on the most unresolved top-3 teams: naming their queen usually fixes several at once
    counts = Counter()
    missed_by = Counter()
    for r in todo.itertuples():
        for u in str(r.roster_ids).split():
            counts[int(u)] += 1
            missed_by[int(u)] += int(r.missed)
    print("\nplayers on the most unresolved top-3 teams (teams, games missed, queen logins/logins):")
    for u, n in counts.most_common(15):
        print(f"  {names.get(u, u)}: {n} teams, {missed_by[u]} games, {queen_logins[u]}/{all_logins[u]}")


if __name__ == "__main__":
    main()
