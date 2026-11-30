"""Challonge brackets linked from HiveMind, challonge/matches.csv, and challonge/placements.csv.

Brackets come from their public embeddable /module page (no API key): the page carries its
data in `window._initialStoreState`, cached raw as cache/challonge/module/<org or _>/<id>.json
(was challonge_fetch.py). For each tournament whose HiveMind matches were refetched this run,
its linked brackets are fetched (or refetched until final, like the matches). matches.csv is
then rebuilt from the cache alone (was scrape_brackets.py), and placements.csv from
matches.csv plus HiveMind-run brackets (was placements.py).

Brackets HiveMind doesn't link (found in team sheets by challonge_discover.py) are not
fetched here.
"""

from __future__ import annotations

import csv
import io
import json
import re
from collections import defaultdict
from datetime import date
from pathlib import Path
from urllib.parse import urlparse

from .hivemind import Log, _log, day_of, is_final, is_live, load_tournaments, matches_path
from .kqcache import Cache, write_atomic

ELIM = ("double elimination", "single elimination")
MATCH_FIELDS = ["hm_tournament_id", "hm_tournament", "date", "hm_bracket_id", "hm_bracket", "challonge_url",
                "bracket", "match_id", "round", "identifier", "state", "team1", "team2", "score1", "score2",
                "winner", "group", "completed_at"]


def bracket_url(bracket_id: str, org: str | None = None) -> str:
    return f"https://{org}.challonge.com/{bracket_id}" if org else f"https://challonge.com/{bracket_id}"


def cache_path(c: Cache, url: str) -> Path:
    """cache/challonge/module/<org or _>/<bracket id>.json"""
    u = urlparse(url)
    org = u.hostname.split(".")[0] if u.hostname and u.hostname.count(".") >= 2 and not u.hostname.startswith("www.") else "_"
    return c.dir / "challonge" / "module" / org / f"{u.path.strip('/').split('/')[-1]}.json"


def fetch_state(c: Cache, url: str) -> dict:
    page = url.rstrip("/") + "/module"
    html = c.read_url(page, accept="text/html").decode("utf-8", "replace")
    # the page fills the state one store at a time: window._initialStoreState['Name'] = {...};
    state = {}
    for m in re.finditer(r"window\._initialStoreState\[['\"](\w+)['\"]\]\s*=\s*", html):
        state[m.group(1)], _ = json.JSONDecoder().raw_decode(html, m.end())
    if not state:
        raise ValueError(f"no bracket data in {page}")
    return state


def get_state(c: Cache, url: str, force: bool = False) -> dict | None:
    return c.get(cache_path(c, url), url + "/module", lambda: fetch_state(c, url), force)


def find_key(obj, key):
    """First value stored under `key` anywhere in a nested JSON object."""
    if isinstance(obj, dict):
        if key in obj:
            return obj[key]
        obj = list(obj.values())
    if isinstance(obj, list):
        for v in obj:
            found = find_key(v, key)
            if found is not None:
                return found
    return None


def bracket_matches(slug: str, state: dict) -> list[dict]:
    names = {}
    for p in find_key(state, "participants") or []:
        names[p["id"]] = p.get("display_name") or p.get("name")
        for gid in p.get("group_player_ids") or []:
            names[gid] = names[p["id"]]
    rows = []
    for rnd, ms in (find_key(state, "matches_by_round") or {}).items():
        for mt in ms:
            p1, p2 = (mt.get("player1") or {}), (mt.get("player2") or {})
            n1 = names.get(p1.get("id")) or p1.get("display_name")
            n2 = names.get(p2.get("id")) or p2.get("display_name")
            games = mt.get("games") or []
            win = mt.get("winner_id")
            rows.append({
                "bracket": slug, "match_id": mt["id"], "round": rnd, "identifier": mt.get("identifier"),
                "state": mt.get("state"), "team1": n1, "team2": n2,
                "score1": sum(g[0] for g in games if len(g) == 2), "score2": sum(g[1] for g in games if len(g) == 2),
                "winner": n1 if win and win == p1.get("id") else n2 if win and win == p2.get("id") else "",
                "group": bool(mt.get("is_group_match")), "completed_at": mt.get("completed_at") or "",
            })
    return rows


def linked_brackets(ms: list) -> dict:
    """HiveMind bracket id -> (Challonge id, org, bracket name) for brackets run on Challonge."""
    out = {}
    for m in ms:
        b = m.get("bracket_info") or {}
        if b.get("linked_bracket_id"):
            out[b["id"]] = (str(b["linked_bracket_id"]), b.get("linked_org") or None, b.get("name"))
    return out


def fetch_brackets(c: Cache, tids: list[int], tours: dict[int, dict], today: date, log: Log = _log) -> int:
    """Fetch the Challonge brackets linked from these tournaments' matches, until final (or while live)."""
    n = 0
    for tid in tids:
        t = tours.get(tid, {})
        day = day_of(t)
        for cid, org, _ in linked_brackets(c.load(matches_path(c, tid)) or []).values():
            url = bracket_url(cid, org)
            path = cache_path(c, url)
            if path.exists() and (day is None or is_final(c, path, day)) and not is_live(t, today):
                continue
            get_state(c, url, force=path.exists())
            n += 1
    log(f"challonge: {n} brackets (re)fetched")
    return n


def write_matches(c: Cache, log: Log = _log) -> int:
    """challonge/matches.csv: every match of every cached Challonge bracket HiveMind links."""
    rows = []
    for tid, t in sorted(load_tournaments(c).items()):
        for hm_bracket, (cid, org, bname) in linked_brackets(c.load(matches_path(c, tid)) or []).items():
            url = bracket_url(cid, org)
            state = c.load(cache_path(c, url))
            if state is None:
                continue
            for r in bracket_matches(cid, state):
                rows.append({"hm_tournament_id": tid, "hm_tournament": t["name"], "date": t["date"],
                             "hm_bracket_id": hm_bracket, "hm_bracket": bname, "challonge_url": url, **r})
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=MATCH_FIELDS)
    w.writeheader()
    w.writerows(rows)
    write_atomic(c.root / "challonge" / "matches.csv", buf.getvalue())
    log(f"challonge: matches.csv {len(rows)} matches")
    return len(rows)


# -- placements -----------------------------------------------------------------------------

def challonge_places(rows: list[dict], kind: str) -> list[tuple[int, str]]:
    """Top 3 of a Challonge elimination bracket: the grand final, then the losers' final (double
    elimination) or the third-place match / both semifinal losers (single elimination)."""
    done = [r for r in rows if r["state"] == "complete" and r["winner"]]
    if not done:
        return []
    loser = lambda r: r["team2"] if r["winner"] == r["team1"] else r["team1"]  # noqa: E731
    top = max(int(r["round"]) for r in done)
    final = max((r for r in done if int(r["round"]) == top), key=lambda r: (r["completed_at"], int(r["match_id"])))
    out = [(1, final["winner"]), (2, loser(final))]
    if kind == "double elimination":
        neg = [r for r in done if int(r["round"]) < 0]
        if neg:
            low = min(int(r["round"]) for r in neg)
            lf = [r for r in neg if int(r["round"]) == low]
            if len(lf) == 1 and loser(lf[0]) not in (final["winner"], loser(final)):
                out.append((3, loser(lf[0])))
    else:
        semis = [r for r in done if int(r["round"]) == top - 1]
        out += [(3, loser(r)) for r in semis if loser(r) not in (final["winner"], loser(final))]
    return out


def hivemind_places(ms: list) -> dict[int, set]:
    """Top 3 of a HiveMind-run bracket: its matches carry winner_place / loser_place. Only the
    final bracket counts: the elimination bracket with the most matches that names a winner."""
    size: dict = defaultdict(int)
    has_winner = set()
    for m in ms:
        b = m.get("bracket_info") or {}
        if b.get("stage_type") in ("double_elim", "single_elim"):
            size[b.get("id")] += 1
            if str(m.get("winner_place")) == "1":
                has_winner.add(b.get("id"))
    main = max(has_winner, key=lambda b: size[b]) if has_winner else None
    places: dict[int, set] = {}
    for m in ms:
        if str(m.get("is_complete")) != "True" or (m.get("bracket_info") or {}).get("id") != main:
            continue
        blue = (m.get("blue_team_info") or {}).get("name")
        gold = (m.get("gold_team_info") or {}).get("name")
        bs, gs = int(m.get("blue_score") or 0), int(m.get("gold_score") or 0)
        win, lose = (blue, gold) if bs > gs else (gold, blue)
        for team, place in ((win, m.get("winner_place")), (lose, m.get("loser_place"))):
            if place not in (None, "None", "") and int(place) <= 3 and team:
                places.setdefault(int(place), set()).add(team)
    return places


def write_placements(c: Cache, log: Log = _log) -> int:
    ch_rows = list(csv.DictReader(open(c.root / "challonge" / "matches.csv")))
    by_bracket: dict[str, list[dict]] = defaultdict(list)
    for r in ch_rows:
        by_bracket[r["challonge_url"]].append(r)
    by_tour: dict[str, list[str]] = defaultdict(list)
    for url, rs in by_bracket.items():
        by_tour[rs[0]["hm_tournament_id"]].append(url)

    out = []
    for tid, urls in by_tour.items():
        best = None
        for url in urls:
            kind = (find_key(c.load(cache_path(c, url)) or {}, "tournament") or {}).get("tournament_type")
            if kind not in ELIM:
                continue
            rs = by_bracket[url]
            teams = {t for r in rs for t in (r["team1"], r["team2"]) if t}
            if best is None or len(teams) > best[0]:
                best = (len(teams), url, kind, rs)
        if best:
            r0 = best[3][0]
            for place, team in challonge_places(best[3], best[2]):
                out.append({"tournament_id": tid, "tournament": r0["hm_tournament"], "date": r0["date"],
                            "source": "challonge",
                            "bracket": r0["hm_bracket"] if len(urls) == 1 else best[1].rsplit("/", 1)[-1],
                            "place": place, "team": team})

    have = {o["tournament_id"] for o in out}
    for f in sorted((c.dir / "hivemind" / "matches_by_tournament").glob("*.json")):
        ms = json.loads(f.read_text())
        if not isinstance(ms, list) or f.stem in have:
            continue
        t = (ms[0].get("tournament") or {}) if ms else {}
        for place, teams in sorted(hivemind_places(ms).items()):
            for team in sorted(teams):
                out.append({"tournament_id": f.stem, "tournament": t.get("name"), "date": t.get("date"),
                            "source": "hivemind", "bracket": "", "place": place, "team": team})

    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=["tournament_id", "tournament", "date", "source", "bracket", "place", "team"])
    w.writeheader()
    w.writerows(sorted(out, key=lambda o: (str(o["date"]), str(o["tournament_id"]), o["place"])))
    write_atomic(c.root / "challonge" / "placements.csv", buf.getvalue())
    log(f"placements: {len(out)} placements in {len({o['tournament_id'] for o in out})} tournaments")
    return len(out)
