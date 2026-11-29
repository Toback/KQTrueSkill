"""One row per tournament team, for the dashboard's team pages.

A team is a (tournament, team name) pair seen in the rated games (results/games.json),
joined to its HiveMind tournament team (kq_tournament_sheets/hivemind/raw/team.json)
for the roster and team-page link, to placements (challonge/placements.csv) for its
finish, and to Challonge brackets (challonge/matches.csv) for bracket links.

"Similar teams" are other teams that share core players: players in at least a
quarter of the team's rated games (or the HiveMind roster when the team has no
rated lineups with known players). Similarity is Jaccard overlap of core sets,
with at least two players shared.

Writes results/teams.json.

    python scripts/export_teams.py
"""

from __future__ import annotations

import csv
import json
import sys
import unicodedata
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.tournament import DEFAULT_SHEETS_DIR  # noqa: E402

SHEETS = DEFAULT_SHEETS_DIR
CORE_SHARE = 0.25
MAX_SIMILAR = 6


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s or "").casefold()
    return "".join(ch for ch in s if ch.isalnum())


def main() -> None:
    tours = {r["name"]: r for r in csv.DictReader(open(SHEETS / "hivemind/tournaments.csv"))}
    tour_by_id = {int(r["tournament_id"]): r for r in tours.values()}
    hm_team = {(int(t["tournament"]), norm(t["name"])): int(t["id"])
               for t in json.load(open(SHEETS / "hivemind/raw/team.json"))}
    roster = defaultdict(dict)  # HM team id -> {user id: name}
    for p in json.load(open(SHEETS / "hivemind/raw/player.json")):
        if p.get("user") and p.get("team"):
            roster[int(p["team"])].setdefault(int(p["user"]), p["name"])
    placements = [r for r in csv.DictReader(open(SHEETS / "challonge/placements.csv")) if r["tournament_id"].isdigit()]
    place = {(int(r["tournament_id"]), norm(r["team"])): int(r["place"]) for r in placements}
    # bracket winners for the site, including winners with no rated games (no team page)
    winners = {}
    for r in placements:
        if r["place"] == "1":
            winners.setdefault(r["tournament_id"], r["team"])
    Path("results/bracket_winners.json").write_text(json.dumps(winners, ensure_ascii=False, sort_keys=True, indent=0))
    brackets = defaultdict(set)
    for r in csv.DictReader(open(SHEETS / "challonge/matches.csv")):
        if r["hm_tournament_id"].isdigit() and r["challonge_url"]:
            brackets[int(r["hm_tournament_id"])].add(r["challonge_url"])
    ratings = {(p["id"], p["role"]): p for p in json.load(open("results/ratings.json"))["players"]}

    # group rated games by (event, team name)
    teams: dict[tuple[str, str], dict] = {}
    for g in json.load(open("results/games.json")):
        if not g["event"] or g["event"] not in tours:
            continue
        for side, other in (("blue", "gold"), ("gold", "blue")):
            name = g[f"{side}_team"]
            if not name:
                continue
            t = teams.setdefault((g["event"], name), {
                "games": 0, "won": 0, "expected": 0.0, "first": g["start"], "last": g["start"],
                "queen": Counter(), "drone": Counter(), "names": {}, "opponents": Counter(), "logged_in": 0})
            won = g["blue_won"] if side == "blue" else not g["blue_won"]
            p = g["p_blue"] if side == "blue" else 1 - g["p_blue"]
            t["games"] += 1
            t["won"] += int(won)
            t["expected"] += p
            t["logged_in"] += g["source"] == "hm"
            t["first"], t["last"] = min(t["first"], g["start"]), max(t["last"], g["start"])
            if g[f"{other}_team"]:
                t["opponents"][g[f"{other}_team"]] += 1
            for i, seat in enumerate(g[side]):
                if seat["id"] is None:
                    continue
                (t["queen"] if i == 0 else t["drone"])[seat["id"]] += 1
                t["names"][seat["id"]] = seat["name"]

    rows, cores = [], {}
    for (event, name), t in teams.items():
        tr = tour_by_id[int(tours[event]["tournament_id"])]
        tid = int(tr["tournament_id"])
        team_id = hm_team.get((tid, norm(name)))
        key = str(team_id) if team_id else f"t{tid}:{name}"
        appear = t["queen"] + t["drone"]
        members = []
        for uid, n in appear.most_common():
            q, d = t["queen"][uid], t["drone"][uid]
            role = "queen" if q >= d else "drone"
            r = ratings.get((uid, role))
            members.append({"id": uid, "name": t["names"][uid], "queen": q, "drone": d,
                            "seat_win": r["seat_win"] if r else None, "role": role})
        listed = roster.get(team_id, {}) if team_id else {}
        for uid, n in listed.items():
            if uid not in appear:
                members.append({"id": uid, "name": n, "queen": 0, "drone": 0, "seat_win": None, "role": None})
        core = {uid for uid, n in appear.items() if uid > 0 and n >= max(2, CORE_SHARE * t["games"])} \
            or set(listed)
        cores[key] = core
        main_queen = t["queen"].most_common(1)[0][0] if t["queen"] else None
        drones = [m["seat_win"] for m in members if m["drone"] and m["seat_win"] is not None
                  and m["drone"] >= CORE_SHARE * t["games"]][:4]
        qr = ratings.get((main_queen, "queen")) if main_queen else None
        rows.append({
            "key": key, "team_id": team_id, "name": name, "event": event, "tournament_id": tid,
            "date": tr["date"], "scene": tr["scene"], "tournament_url": tr["url"],
            "team_url": f"https://kqhivemind.com/tournament-team/{team_id}" if team_id else None,
            "brackets": sorted(brackets.get(tid, [])),
            "place": place.get((tid, norm(name))),
            "games": t["games"], "won": t["won"], "expected": round(t["expected"], 2),
            "logged_in": t["logged_in"], "first": t["first"], "last": t["last"],
            "queen_id": main_queen, "queen": t["names"].get(main_queen) if main_queen else None,
            "queen_seat_win": qr["seat_win"] if qr else None,
            "drone_seat_win": round(sum(drones) / len(drones), 4) if drones else None,
            "members": members,
            "opponents": [{"name": n, "games": c} for n, c in t["opponents"].most_common()],
        })

    by_player = defaultdict(set)
    for k, c in cores.items():
        for uid in c:
            by_player[uid].add(k)
    info = {r["key"]: r for r in rows}
    for r in rows:
        mine = cores[r["key"]]
        shared = Counter(k for uid in mine for k in by_player[uid] if k != r["key"])
        sims = []
        for k, n in shared.items():
            if n < 2:
                continue
            o = info[k]
            jac = n / len(mine | cores[k])
            names = sorted((r_["name"] for r_ in r["members"] if r_["id"] in cores[k] and r_["id"] in mine))
            sims.append({"key": k, "name": o["name"], "event": o["event"], "date": o["date"], "place": o["place"],
                         "shared": n, "overlap": round(jac, 3), "shared_names": names,
                         "same_queen": o["queen_id"] is not None and o["queen_id"] == r["queen_id"]})
        r["similar"] = sorted(sims, key=lambda s: (-s["overlap"], -s["shared"], s["date"]))[:MAX_SIMILAR]
        r["n_similar"] = len(sims)

    # teams in the tournament: HiveMind's registered count, else the teams seen in rated games
    seen = Counter(r["tournament_id"] for r in rows)
    for r in rows:
        r["n_teams"] = int(tour_by_id[r["tournament_id"]]["num_teams"] or 0) or seen[r["tournament_id"]]
    for r in rows:
        for sm in r["similar"]:
            sm["n_teams"] = info[sm["key"]]["n_teams"]
    rows.sort(key=lambda r: (r["date"], r["event"], r["place"] or 99, r["name"]))
    Path("results/teams.json").write_text(json.dumps(rows, ensure_ascii=False))
    linked = sum(r["team_id"] is not None for r in rows)
    print(f"wrote results/teams.json: {len(rows)} teams in {len({r['tournament_id'] for r in rows})} tournaments; "
          f"{linked} linked to a HiveMind team, {sum(r['place'] is not None for r in rows)} with a placement, "
          f"{sum(bool(r['similar']) for r in rows)} with similar teams")


if __name__ == "__main__":
    main()
