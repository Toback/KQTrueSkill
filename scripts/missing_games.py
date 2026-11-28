"""Find rated games we're missing for teams that finished well at big tournaments, and why.

For every top-3 placement (kq_tournament_sheets/challonge/placements.csv) at a
tournament with at least --min-teams teams, counts the team's HiveMind tournament
games and how many made it into the ratings, and sorts the rest by cause:

  not matched     the game names this team but couldn't be tied to one HiveMind
                  tournament (the other team's name isn't on that tournament's
                  rosters, or the name fits two tournaments)
  own lineup      matched, but this team's lineup couldn't be built
                  (queen unknown, roster too small, roster has extra subs, ...)
  opponent only   this team's lineup was fine; the other team's wasn't

Each row gets a fix: which data file to edit and with what evidence (likely
queen, players who signed in for the team but aren't on its roster, roster
members never seen). Priority favors many missing games, bigger fields and
higher places. A second table lists the opponents that block the most of these
games, since fixing one of them recovers games for several good teams.

Writes results/missing_games.csv, results/missing_games.md, results/roster_additions_suggested.csv and
results/missing_games_worklist.json (the rows with rosters, for the worklist artifact).

    python scripts/missing_games.py
    python scripts/missing_games.py --min-teams 24
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import BLUE_DRONES, BLUE_QUEEN, GOLD_DRONES, GOLD_QUEEN, load_games, read_hivemind  # noqa: E402
from kqtrueskill.stale import drop_stale  # noqa: E402
from kqtrueskill.tournament import (DEFAULT_SHEETS_DIR, MATCH_WINDOW_DAYS, _load_rosters,  # noqa: E402
                                    load_tournament_games, norm_name, same_person_name)

PLACE_WEIGHT = {1: 1.5, 2: 1.2, 3: 1.0}
FIX = {
    "queen unknown": "name the queen in data/known_queens.csv",
    "queen also logged in as drone": "name the queen in data/known_queens.csv (a sign-in contradicts the guess)",
    "roster too small": "add the missing players to data/roster_additions.csv",
    "roster has extra subs": "name the queen, or say who played, in data/known_queens.csv / roster_additions.csv",
    "not matched": "check the team names on these games against the HiveMind tournament",
}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-teams", type=int, default=12, help="smallest tournament (registered teams) to include")
    ap.add_argument("--top", type=int, default=40, help="rows in the markdown report")
    args = ap.parse_args()

    ug = read_hivemind("usergame.csv", usecols=["game_id", "position_id", "user_id", "name"])
    rosters = _load_rosters(DEFAULT_SHEETS_DIR, ug)
    logins = ug.dropna(subset=["user_id"]).copy()
    logins["user_id"] = logins.user_id.astype(int)
    queen_logins = Counter(logins[logins.position_id.isin([BLUE_QUEEN, GOLD_QUEEN])].user_id)
    all_logins = Counter(logins.user_id)
    names = logins.dropna(subset=["name"]).groupby("user_id").name.agg(lambda s: s.value_counts().index[0]).to_dict()
    for p in json.load(open(DEFAULT_SHEETS_DIR / "hivemind/raw/player.json")):
        names.setdefault(int(p["user"]) if p["user"] else -int(p["id"]), p["name"])
    seat = defaultdict(dict)  # evidence uses sign-ins with stale ones (left over from another team) removed
    fresh = drop_stale(logins, read_hivemind("game.csv", usecols=["id", "start_time", "end_time", "cabinet_id",
                                                                  "tournament_match_id", "blue_team", "gold_team"]))
    for gid, pos, uid in fresh[["game_id", "position_id", "user_id"]].itertuples(index=False):
        seat[int(gid)][int(pos)] = int(uid)

    hm = {g.id: g for g in load_games()}
    tourn, stats = load_tournament_games()
    used = dict(hm)
    used.update({g.id: g for g in tourn if g.id not in used})
    data_end = max(g.start for g in used.values()).strftime("%Y-%m-%d")

    games_of: dict[int, list[int]] = defaultdict(list)
    side_of: dict[tuple[int, int], str] = {}
    for gid, (bt, gt) in stats.teams_of.items():
        games_of[bt].append(gid)
        games_of[gt].append(gid)
        side_of[(gid, bt)], side_of[(gid, gt)] = "blue", "gold"

    # tournament games that name a team but weren't tied to a tournament, by normalized team name
    g = read_hivemind("game.csv", usecols=["id", "start_time", "tournament_match_id", "blue_team", "gold_team",
                                           "winning_team"])
    g = g[g.tournament_match_id.notna() & g.blue_team.notna() & g.gold_team.notna()
          & g.winning_team.isin(["blue", "gold"]) & ~g.id.isin(stats.tournament_of)]
    g["day"] = pd.to_datetime(g.start_time, utc=True, format="mixed").dt.tz_convert(None).dt.normalize()
    unmatched = defaultdict(list)
    for r in g.itertuples(index=False):
        for name in (r.blue_team, r.gold_team):
            unmatched[norm_name(name)].append((int(r.id), r.day))

    tours = pd.read_csv(DEFAULT_SHEETS_DIR / "hivemind/tournaments.csv").set_index("tournament_id")
    hm_teams = json.load(open(DEFAULT_SHEETS_DIR / "hivemind/raw/team.json"))
    # teams with a HiveMind roster; the rest get one from sign-ins (tournament.py), so additions would replace it
    hm_rostered = {int(p["team"]) for p in json.load(open(DEFAULT_SHEETS_DIR / "hivemind/raw/player.json")) if p["team"]}
    team_names = {int(t["id"]): t["name"] for t in hm_teams}
    tour_of_team = {int(t["id"]): t["tournament"] for t in hm_teams}
    placements = pd.read_csv(DEFAULT_SHEETS_DIR / "challonge" / "placements.csv")
    placements = placements[placements.tournament_id.astype(str).str.isdigit()]
    placements["tournament_id"] = placements.tournament_id.astype(int)
    placements = placements[placements.date.astype(str) <= data_end]
    placements["n_teams"] = placements.tournament_id.map(tours.num_teams).fillna(0).astype(int)
    placements = placements[placements.n_teams >= args.min_teams]

    rows, blockers, suggest = [], defaultdict(lambda: {"games": 0, "for": set(), "why": Counter()}), []
    for p in placements.itertuples():
        tid = int(p.tournament_id)
        team = rosters.team_ids.get((tid, norm_name(p.team)))
        day0 = rosters.tour_date.get(tid)
        nm = [gid for gid, day in unmatched.get(norm_name(p.team), [])
              if day0 is not None and MATCH_WINDOW_DAYS[0] <= (day - day0).days <= MATCH_WINDOW_DAYS[1]]
        gids = games_of.get(team, []) if team else []
        rated = [x for x in gids if x in used]
        own, opp = Counter(), Counter()
        for x in gids:
            if x in used:
                continue
            drops = stats.dropped_games.get(x, [])
            mine = [why for t, why in drops if t == team]
            if mine:
                own[mine[0]] += 1
            else:
                opp_team = next((t for t, _ in drops if t != team), None)
                opp[opp_team] += 1
                if opp_team is not None:
                    b = blockers[opp_team]
                    b["games"] += 1
                    b["for"].add(f"{p.team} ({p.tournament})")
                    b["why"].update(why for t, why in drops if t == opp_team)
        missing = sum(own.values()) + sum(opp.values()) + len(nm)
        members = list(dict.fromkeys(rosters.roster.get(team, []))) if team else []

        # evidence for a fix: queen candidates, sign-ins for this team by non-members, members never seen
        signed = Counter()
        for x in gids:
            side = side_of[(x, team)]
            for pos in ((BLUE_QUEEN, *BLUE_DRONES) if side == "blue" else (GOLD_QUEEN, *GOLD_DRONES)):
                u = seat.get(x, {}).get(pos)
                if u is not None:
                    signed[u] += 1
        outsiders = [u for u, _ in signed.most_common() if u not in members]
        # roster additions the sign-ins support: a non-member in 25%+ of the team's games (3+), on a team that has a
        # HiveMind roster and loses games to its own lineup. Each one either replaces the unlinked roster entry with
        # their name (the same person) or fills an open spot, so the roster never grows past five.
        if sum(own.values()) and team in hm_rostered:
            anon = {m: norm_name(names.get(m, "")) for m in members if m < 0}
            open_spots = 5 - len(members)
            for u in outsiders:
                if signed[u] < max(3, 0.25 * len(gids)):
                    continue
                same = [m for m, n in anon.items() if same_person_name(n, norm_name(str(names.get(u, ""))))]
                if len(same) == 1:
                    anon.pop(same[0])
                elif open_spots > 0:
                    open_spots -= 1
                else:
                    continue
                suggest.append({"tournament_id": tid, "tournament": p.tournament, "team": p.team, "user_id": u,
                                "player": names.get(u, u), "games_signed_in": signed[u], "team_games": len(gids),
                                "replaces_unlinked_entry": len(same) == 1,
                                "place": int(p.place), "n_teams": p.n_teams})
        never = [u for u in members if all_logins[u] == 0]
        cands = sorted((u for u in members if queen_logins[u] >= 3), key=lambda u: -queen_logins[u] / all_logins[u])
        known = team in rosters.known_queens if team else False

        main_cause = max([*own.items(), ("not matched", len(nm)), ("opponent's lineup", sum(opp.values()))],
                         key=lambda kv: kv[1])[0] if missing else ""
        fix = FIX.get(main_cause, "fix the opponents listed" if main_cause == "opponent's lineup" else "")
        if team is None and missing == 0:
            main_cause, fix = "team not in HiveMind rosters", "check the placement's team name against HiveMind"
        priority = missing * PLACE_WEIGHT.get(int(p.place), 1.0) * math.log2(max(p.n_teams, 4) / 4)
        rows.append({
            "priority": round(priority, 1), "date": p.date, "tournament_id": tid, "tournament": p.tournament,
            "n_teams": p.n_teams, "place": int(p.place), "team": p.team, "team_id": team,
            "hivemind_games": len(gids) + len(nm), "rated": len(rated), "missing": missing,
            "main_cause": main_cause, "fix": fix,
            "own_lineup": "; ".join(f"{w} {n}" for w, n in own.most_common()),
            "opponent_only": sum(opp.values()),
            "blocking_opponents": "; ".join(f"{team_names.get(t, t)} ({n})" for t, n in opp.most_common(3) if t is not None),
            "not_matched": len(nm), "known_queen": known,
            "likely_queen": (f"{names.get(cands[0], cands[0])} ({queen_logins[cands[0]]} of {all_logins[cands[0]]} "
                             "sign-ins at queen)") if cands and not known else "",
            "signed_in_not_on_roster": "; ".join(f"{names.get(u, u)} #{u} ({signed[u]} games)" for u in outsiders[:4]),
            "roster": "; ".join(f"{names.get(u, u)}" for u in members),
            "roster_never_signed_in": "; ".join(str(names.get(u, u)) for u in never),
            "_members": [{"id": u, "name": str(names.get(u, u)), "queen_signins": queen_logins[u],
                          "signins": all_logins[u], "here": signed[u]} for u in members]
                        + [{"id": u, "name": str(names.get(u, u)), "queen_signins": queen_logins[u],
                            "signins": all_logins[u], "here": signed[u], "not_on_roster": True} for u in outsiders[:4]],
            "_own": dict(own), "_blocking": [{"team_id": t, "team": team_names.get(t, str(t)), "games": n}
                                             for t, n in opp.most_common(5) if t is not None],
        })

    df = pd.DataFrame(rows).sort_values(["priority", "date"], ascending=[False, False])
    df.drop(columns=[c for c in df.columns if c.startswith("_")]).to_csv("results/missing_games.csv", index=False)
    sg = pd.DataFrame(suggest)
    sg.to_csv("results/roster_additions_suggested.csv", index=False)

    todo = df[df.missing > 0]
    cause = Counter()
    for r in todo.itertuples():
        for part in filter(None, r.own_lineup.split("; ")):
            w, n = part.rsplit(" ", 1)
            cause[w] += int(n)
        cause["opponent's lineup"] += r.opponent_only
        cause["not matched"] += r.not_matched
    lines = ["# Missing rated games for top-3 teams at big tournaments", "",
             f"Top-3 finishes at tournaments with {args.min_teams}+ teams, through {data_end}: {len(df)} placements; "
             f"{len(todo)} are missing games, {int(todo.missing.sum())} games in all "
             f"({int(df.rated.sum())} of {int(df.hivemind_games.sum())} HiveMind games are rated).", "",
             "Causes, in games: " + ", ".join(f"{k} {v}" for k, v in cause.most_common()) + ".", ""]
    lines += ["| Priority | Date | Tournament | Place | Team | Rated / HiveMind | Main cause | Fix | Evidence |",
              "|---|---|---|---|---|---|---|---|---|"]
    for r in todo.head(args.top).itertuples():
        ev = "; ".join(x for x in (
            f"likely queen {r.likely_queen}" if r.likely_queen else "",
            f"signed in, not on roster: {r.signed_in_not_on_roster}" if r.signed_in_not_on_roster else "",
            f"never signed in: {r.roster_never_signed_in}" if r.roster_never_signed_in else "",
            f"blocked by {r.blocking_opponents}" if r.blocking_opponents else "") if x)
        lines.append(f"| {r.priority} | {r.date} | {r.tournament} | {r.place} / {r.n_teams} | {r.team} | "
                     f"{r.rated} / {r.hivemind_games} | {r.main_cause} | {r.fix} | {ev} |")
    lines += ["", "## Opponents blocking the most of these games", "",
              "Fixing one of these teams' lineups recovers games for every good team that played them.", "",
              "| Team | Tournament | Games blocked | Why | For |", "|---|---|---|---|---|"]
    for t, b in sorted(blockers.items(), key=lambda kv: -kv[1]["games"])[:20]:
        lines.append(f"| {team_names.get(t, t)} | {tours.name.get(tour_of_team.get(t), '')} | {b['games']} | "
                     f"{', '.join(f'{w} {n}' for w, n in b['why'].most_common(2))} | {'; '.join(sorted(b['for']))} |")
    lines += ["", f"## Suggested roster additions ({len(sg)})", "",
              "Players who signed in for a team in at least a quarter of its games (3+) but aren't on its HiveMind "
              "roster, on teams losing games to their own lineup. Listed in results/roster_additions_suggested.csv; "
              "copy the ones that are right into data/roster_additions.csv.", ""]
    Path("results/missing_games.md").write_text("\n".join(lines) + "\n")

    # worklist for the artifact: placements still missing games, then the opponents blocking the most
    def clean(v):
        return None if isinstance(v, float) and math.isnan(v) else v
    work = []
    for r in todo.to_dict("records"):
        tkey = r["team_id"] if r["team_id"] is not None else "x" + hashlib.md5(norm_name(r["team"]).encode()).hexdigest()[:8]
        work.append({"key": f"{r['tournament_id']}-{tkey}", "kind": "placement",
                     **{k: clean(v) for k, v in r.items() if not k.startswith("_")},
                     "members": r["_members"], "own": r["_own"], "blocking": r["_blocking"]})
    for t, b in sorted(blockers.items(), key=lambda kv: -kv[1]["games"])[:30]:
        tid = tour_of_team.get(t)
        members = list(dict.fromkeys(rosters.roster.get(t, [])))
        work.append({"key": f"{tid}-{t}", "kind": "blocker", "team_id": t, "team": team_names.get(t, str(t)),
                     "tournament_id": tid, "tournament": tours.name.get(tid, ""), "date": str(rosters.tour_date.get(tid, ""))[:10],
                     "n_teams": int(tours.num_teams.get(tid, 0) or 0), "missing": b["games"],
                     "main_cause": b["why"].most_common(1)[0][0] if b["why"] else "", "blocks_for": sorted(b["for"]),
                     "members": [{"id": u, "name": str(names.get(u, u)), "queen_signins": queen_logins[u],
                                  "signins": all_logins[u]} for u in members]})
    Path("results/missing_games_worklist.json").write_text(
        "[\n" + ",\n".join(json.dumps(w, ensure_ascii=False, default=str) for w in work) + "\n]\n")
    print("\n".join(lines[:8]))
    print(f"wrote results/missing_games.csv ({len(df)} placements), results/missing_games.md, "
          f"results/roster_additions_suggested.csv ({len(sg)} suggestions)")


if __name__ == "__main__":
    main()
