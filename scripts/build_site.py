"""Build the static KQ ratings site (for GitHub Pages) from results/.

Pages:
  index.html                 leaderboards (queens, drones) and every tournament
  tournaments/<id>.html      the field: placing, queen, record vs expectation, links
  teams/<key>.html           roster, similar teams, the team's games, links
  players/<id>.html          ratings, aliases, every tournament team
  method.html                how the ratings are made and checked

Run after export_ratings.py, export_teams.py and export_aliases.py.

    python scripts/build_site.py            # writes site/
"""

from __future__ import annotations

import csv
import hashlib
import json
import math
import shutil
from collections import defaultdict
from datetime import date, timedelta
from html import escape
from pathlib import Path


OUT = Path("site")
MIN_BOARD_GAMES = 25
# team names on player pages are cut to this many characters (the 98th percentile of tournament team
# names, so only the rare joke-length name gets an ellipsis; the full name is in the link's tooltip)
TEAM_NAME_MAX = 37
NEARBY_DAYS = 60  # rating chart hover: tournaments within this many days of the hovered day
SIM_NOTE = "Teams sharing two or more of this team's core players (in a quarter or more of its games), closest first."
NO_SIM_NOTE = "No other team shares two of this team's core players."

CSS = """
:root { --bg: #fbfaf7; --fg: #1d1c1a; --muted: #6b675f; --line: #e3ded4; --panel: #ffffff;
  --accent: #8a5a00; --good: #1f7a3f; --bad: #a3322a; --blue: #2f6fd6; --gold: #c18a00;
  --s-queen: #2a78d6; --s-drone: #eb6834; }
@media (prefers-color-scheme: dark) {
  :root { --bg: #161513; --fg: #ece8e1; --muted: #a29d93; --line: #34312c; --panel: #1f1d1a;
    --accent: #e0b057; --good: #6fcf8f; --bad: #f08a80; --blue: #7aa7f0; --gold: #e3b341;
    --s-queen: #3987e5; --s-drone: #d95926; } }
* { box-sizing: border-box; }
body { margin: 0; background: var(--bg); color: var(--fg); font: 15px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif;
  font-variant-numeric: tabular-nums; }
main { max-width: 1100px; margin: 0 auto; padding: 24px 16px 64px; display: grid; gap: 22px; }
nav { display: flex; gap: 16px; flex-wrap: wrap; font-size: 14px; }
h1 { font-family: Georgia, "Times New Roman", serif; font-weight: 400; font-size: 30px; margin: 0; line-height: 1.2; }
h2 { font-size: 18px; font-weight: 600; margin: 8px 0 0; }
p { margin: 0; max-width: 72ch; }
a { color: inherit; text-decoration: underline; text-decoration-color: var(--line); text-underline-offset: 3px; }
a:hover { text-decoration-color: currentColor; }
.muted { color: var(--muted); font-size: 13px; }
.card { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; overflow-x: auto; }
table { border-collapse: collapse; width: 100%; }
th, td { padding: 6px 10px; border-bottom: 1px solid var(--line); text-align: right; white-space: nowrap; }
th { font-weight: 600; color: var(--muted); font-size: 12px; }
th:first-child, td:first-child, .l { text-align: left; }
td.w { white-space: normal; min-width: 18ch; text-align: left; }
.good { color: var(--good); } .bad { color: var(--bad); }
.pill { display: inline-block; padding: 0 6px; border-radius: 999px; font-size: 12px; border: 1px solid var(--line); }
.blue { border-color: var(--blue); } .gold { border-color: var(--gold); }
.links { display: flex; flex-wrap: wrap; gap: 6px 16px; font-size: 14px; }
.grid2 { display: grid; gap: 18px; grid-template-columns: repeat(auto-fit, minmax(min(100%, 420px), 1fr)); }
.stats { display: flex; flex-wrap: wrap; gap: 10px 28px; }
.stat b { display: block; font-size: 22px; font-weight: 500; }
input[type=search] { font: inherit; padding: 6px 10px; border: 1px solid var(--line); border-radius: 6px; background: var(--panel); color: var(--fg); width: min(100%, 20em); }
.queen { font-weight: 600; }
.chart { padding: 8px 4px 4px; }
.games { display: grid; gap: 8px; }
.games details { background: var(--panel); border: 1px solid var(--line); border-radius: 8px; }
.games summary { padding: 8px 12px; cursor: pointer; }
.games details .card { border: 0; border-top: 1px solid var(--line); border-radius: 0; }
.doc { display: grid; gap: 14px; max-width: 860px; }
.doc h2 { font-size: 21px; margin-top: 18px; } .doc h3 { font-size: 16px; margin: 6px 0 0; }
.doc p, .doc li { max-width: 76ch; } .doc ul, .doc ol { margin: 0; padding-left: 22px; display: grid; gap: 6px; }
.doc .lede { font-size: 17px; color: var(--muted); }
.doc .toc { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 14px; }
.doc code { font-size: 13px; background: var(--panel); border: 1px solid var(--line); border-radius: 4px; padding: 0 4px; }
.note { padding: 14px 16px; display: grid; gap: 8px; }
.note h2 { margin: 0; }
.chart .plot { width: 100%; min-width: 560px; height: 260px; }
"""

CHART_JS = """
document.querySelectorAll('.chart .plot').forEach((el) => {
  if (!window.Plotly) return;
  const blob = JSON.parse(el.parentElement.querySelector('script').textContent);
  const series = blob.series, near = blob.near;
  const css = getComputedStyle(document.documentElement), v = (n) => css.getPropertyValue(n).trim();
  const traces = [];
  for (const s of series) {
    const c = v('--s-' + s.role);
    traces.push({x: s.d, y: s.hi, mode: 'lines', line: {width: 0, shape: 'hv'}, hoverinfo: 'skip', showlegend: false},
      {x: s.d, y: s.lo, mode: 'lines', line: {width: 0, shape: 'hv'}, fill: 'tonexty', fillcolor: c + '26', hoverinfo: 'skip', showlegend: false},
      {x: s.d, y: s.sw, mode: 'lines', name: s.label, line: {color: c, width: 2, shape: 'hv'},
       customdata: s.d.map((_, i) => [s.lo[i], s.hi[i], s.g[i], s.ev[i] ? ' · ' + s.ev[i] : '']),
       hovertemplate: '%{y:.1%} (%{customdata[0]:.1%}–%{customdata[1]:.1%}) · %{customdata[2]} games%{customdata[3]}<extra>' + s.label + '</extra>'});
  }
  // tournament finishes near the hovered day, as one more row of the unified hover (an invisible trace)
  const yLow = Math.min(...series.flatMap((s) => s.lo));
  if (near.d.length) traces.push({x: near.d, y: near.d.map(() => yLow), mode: 'markers', marker: {opacity: 0},
    showlegend: false, customdata: near.t, hovertemplate: '<b>Finishes within NEARBY_DAYS days</b><br>%{customdata}<extra></extra>'});
  // hide stretches of 6+ months with no games, so the axis spans only the player's playing periods
  const days = [...new Set(series.flatMap((s) => s.d))].sort();
  const breaks = [];
  for (let i = 1; i < days.length; i++) {
    const a = new Date(days[i - 1]), b = new Date(days[i]);
    if (b - a > 182 * 864e5) breaks.push({bounds: [new Date(+a + 30 * 864e5).toISOString().slice(0, 10), new Date(+b - 30 * 864e5).toISOString().slice(0, 10)]});
  }
  Plotly.newPlot(el, traces, {
    // no drag-to-zoom: a drag or swipe over the chart should scroll the page, and taps just show the hover
    margin: {l: 44, r: 12, t: series.length > 1 ? 28 : 8, b: 28}, hovermode: 'x unified', dragmode: false,
    paper_bgcolor: 'rgba(0,0,0,0)', plot_bgcolor: 'rgba(0,0,0,0)',
    font: {family: 'system-ui, sans-serif', size: 12, color: v('--muted')},
    hoverlabel: {bgcolor: v('--panel'), bordercolor: v('--line'), font: {color: v('--fg')}},
    showlegend: series.length > 1, legend: {orientation: 'h', x: 0, y: 1.12, traceorder: 'normal'},
    xaxis: {gridcolor: v('--line'), zeroline: false, rangebreaks: breaks, range: [days[0], days[days.length - 1]], fixedrange: true},
    yaxis: {tickformat: '.0%', gridcolor: v('--line'), zeroline: false, fixedrange: true},
  }, {displayModeBar: false, responsive: true, scrollZoom: false, doubleClick: false});
});
""".replace("NEARBY_DAYS", str(NEARBY_DAYS))

FILTER_JS = """
document.querySelectorAll('input[data-filter]').forEach((inp) => {
  const rows = [...document.querySelectorAll(inp.dataset.filter + ' tbody tr')];
  inp.addEventListener('input', () => {
    const q = inp.value.trim().toLowerCase();
    rows.forEach((r) => { r.hidden = q && !r.textContent.toLowerCase().includes(q); });
  });
});
"""


def clip(name, n: int = TEAM_NAME_MAX) -> str:
    name = "" if name is None else str(name)
    return name if len(name) <= n else name[: n - 1].rstrip() + "…"


def e(x) -> str:
    return escape("" if x is None else str(x))


def pct(x) -> str:
    return "–" if x is None else f"{100 * float(x):.1f}%"


def ordinal(n) -> str:
    if n is None:
        return ""
    n = int(n)
    return {1: "1st", 2: "2nd", 3: "3rd"}.get(n, f"{n}th")


def place_of(place, n_teams) -> str:
    """"3rd / 30": a top-three place over the number of teams in the tournament."""
    if place is None:
        return ""
    return f"{ordinal(place)} / {n_teams}" if n_teams else ordinal(place)


def finish_of(t: dict) -> str:
    """"5th–6th / 28": a team's knockout finish over the number of teams in the tournament
    ("Groups" when it didn't reach the knockout bracket); else its top-three place."""
    f = t.get("finish")
    if f:
        return f"{f['label']} / {t['n_teams']}" if t.get("n_teams") else f["label"]
    return place_of(t.get("place"), t.get("n_teams"))


def finish_key(t: dict) -> int:
    f = t.get("finish")
    return f["first"] if f and "first" in f else (t["place"] or 999) if not f else 500


def team_file(key: str) -> str:
    return key if key.isdigit() else "x" + hashlib.md5(key.encode()).hexdigest()[:10]


def page(title: str, body: str, depth: int, updated: str) -> str:
    up = "../" * depth
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)} · KQ Ratings</title><link rel="stylesheet" href="{up}style.css"></head>
<body><main>
<nav><a href="{up}index.html">KQ Ratings</a><a href="{up}index.html#tournaments">Tournaments</a><a href="{up}method.html">How it works</a></nav>
{body}
<p class="muted">Data from HiveMind (kqhivemind.com) through {e(updated)}. Tournament lineups are inferred from rosters unless all ten players signed in, so a seat can be wrong.</p>
</main><script>{FILTER_JS}{CHART_JS}</script></body></html>
"""


PLOTLY = "https://cdn.jsdelivr.net/npm/plotly.js-basic-dist-min@2.35.2/plotly-basic.min.js"


def nearby_summary(day: date, finishes: list[tuple[date, str]]) -> str:
    """Hover text: the player's tournament finishes within NEARBY_DAYS of a day, nearest four, in date order."""
    near = sorted((abs((d - day).days), d, txt) for d, txt in finishes if abs((d - day).days) <= NEARBY_DAYS)[:4]
    return "<br>".join(txt for _, _, txt in sorted(near, key=lambda x: x[1]))


def rating_chart(series: list[dict], finishes: list[tuple[date, str]] = ()) -> str:
    """Seat win % over time with plotly.js: one line per role, a mu±sigma band, unified hover.
    series: [{"label", "role", "pts": [(day number, seat win, lo, hi, games so far, event)]}].
    finishes: (date, "Mar 4 · Event · 3rd / 20 · 9–4") for each of the player's tournament teams; the
    hover lists those near the hovered day."""
    series = [s for s in series if len(s["pts"]) >= 2]
    if not series:
        return ""
    epoch = date(1970, 1, 1)
    data = [{"label": s["label"], "role": s["role"],
             "d": [(epoch + timedelta(days=p[0])).isoformat() for p in s["pts"]],
             "sw": [p[1] for p in s["pts"]], "lo": [p[2] for p in s["pts"]], "hi": [p[3] for p in s["pts"]],
             "g": [p[4] for p in s["pts"]], "ev": [p[5] or "" for p in s["pts"]]} for s in series]
    days = sorted({p[0] for s in series for p in s["pts"]})
    near = {"d": [], "t": []}
    if finishes:
        for dn in days:
            near["d"].append((epoch + timedelta(days=dn)).isoformat())
            near["t"].append(nearby_summary(epoch + timedelta(days=dn), list(finishes)) or "none")
    data = {"series": data, "near": near}
    blob = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return (f'<div class="card chart"><div class="plot" role="img" aria-label="Seat win over time"></div>'
            f'<script type="application/json">{blob}</script></div><script src="{PLOTLY}"></script>')


def table(headers: list[str], rows: list[list[str]], tid: str = "", left: set[int] = frozenset()) -> str:
    th = "".join(f'<th class="l">{h}</th>' if i in left else f"<th>{h}</th>" for i, h in enumerate(headers))
    trs = "".join("<tr>" + "".join(f'<td class="l">{c}</td>' if i in left else f"<td>{c}</td>"
                                   for i, c in enumerate(r)) + "</tr>" for r in rows)
    return f'<div class="card"><table{f" id={tid!r}" if tid else ""}><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table></div>'


def main() -> None:
    ratings_doc = json.load(open("results/ratings.json"))
    ratings = ratings_doc["players"]
    updated = ratings_doc["data_end"]
    teams = json.load(open("results/teams.json"))
    games = json.load(open("results/games.json"))
    aliases = {r["id"]: r["aliases"] for r in json.load(open("results/aliases.json"))} \
        if Path("results/aliases.json").exists() else {}
    stats = {(r["id"], r["role"]): r for r in json.load(open("results/player_stats.json"))} \
        if Path("results/player_stats.json").exists() else {}
    # rating over time (scripts/export_player_history.py: one row per player, role and day played)
    history = defaultdict(lambda: defaultdict(list))
    epoch = date(1970, 1, 1)
    for h in json.load(open("results/player_history.json")) if Path("results/player_history.json").exists() else []:
        history[h["id"]][h["role"]].append(((date.fromisoformat(h["d"]) - epoch).days, h["sw"], h["lo"], h["hi"], h["g"], h.get("ev", "")))
    # teammates: games together, record, and wins vs the pregame expectation
    mate_stats = defaultdict(lambda: defaultdict(lambda: [0, 0, 0.0, 0.0]))  # pid -> mate -> games, wins, expected, var
    for g in games:
        for side in ("blue", "gold"):
            p = g["p_blue"] if side == "blue" else 1 - g["p_blue"]
            won = g["blue_won"] == (side == "blue")
            ids = [x["id"] for x in g[side] if x["id"] is not None]
            for a in ids:
                for b in ids:
                    if a != b:
                        m = mate_stats[a][b]
                        m[0] += 1
                        m[1] += won
                        m[2] += p
                        m[3] += p * (1 - p)
    legacy = json.load(open("results/legacy.json")) if Path("results/legacy.json").exists() \
        else {"tournaments": [], "players": {}}
    # bracket winners, for tournaments whose winning team has no rated games (no team page)
    bracket_winner = {int(k): v for k, v in json.load(open("results/bracket_winners.json")).items()} \
        if Path("results/bracket_winners.json").exists() else {}  # scripts/export_teams.py
    legacy_queen = {(r["code"], r["team"]): r for r in csv.DictReader(open("data/legacy_queens.csv"))} \
        if Path("data/legacy_queens.csv").exists() else {}
    # lineup order: queen first, then drones by warrior score (scripts/export_player_stats.py)
    wscore = {pid: r["warrior_score"] for (pid, role), r in stats.items() if role == "drone" and r.get("warrior_score") is not None}

    def by_warrior(seats):
        return sorted(seats, key=lambda x: -wscore.get(x["id"], 0.0))

    def roster_order(members):
        """Queens first (most queen games), then drones by warrior score, then roster-only names."""
        return sorted(members, key=lambda m: (m["queen"] <= m["drone"], -m["queen"] if m["queen"] > m["drone"] else 0,
                                              m["queen"] + m["drone"] == 0, -wscore.get(m["id"], 0.0)))

    names = {x["id"]: x["name"] for g in games for s in ("blue", "gold") for x in g[s] if x["id"] is not None}
    rating = {(p["id"], p["role"]): p for p in ratings}
    for p in ratings:
        names.setdefault(p["id"], p["name"])
    scene = {p["id"]: p["scene"] for p in ratings if p.get("scene")}
    tfile = {t["key"]: team_file(t["key"]) for t in teams}
    tid_of = {t["key"]: t["tournament_id"] for t in teams}
    team_by_ev = {(t["event"], t["name"]): t for t in teams}
    by_tour = defaultdict(list)
    for t in teams:
        by_tour[t["tournament_id"]].append(t)
    player_teams = defaultdict(list)
    for t in teams:
        for m in t["members"]:
            if m["id"] > 0:
                player_teams[m["id"]].append((t, m))
    games_by_team = defaultdict(list)
    for g in games:
        for side in ("blue", "gold"):
            t = team_by_ev.get((g["event"], g[f"{side}_team"]))
            if t:
                games_by_team[t["key"]].append((g, side))
    has_page = {pid for pid in names if pid > 0}

    def plink(pid, name=None, depth=1, cls=""):
        name = name or names.get(pid, f"#{pid}")
        if pid is None or pid not in has_page:
            return e(name)
        c = f' class="{cls}"' if cls else ""
        return f'<a{c} href="{"../" * depth}players/{pid}.html">{e(name)}</a>'

    def tlink(t, depth=1, label=None, clipped=False):
        label = label or t["name"]
        title = f' title="{e(label)}"' if clipped and clip(label) != label else ""
        return f'<a href="{"../" * depth}teams/{tfile[t["key"]]}.html"{title}>{e(clip(label) if clipped else label)}</a>'

    def tourlink(tid, label, depth=1):
        return f'<a href="{"../" * depth}tournaments/{tid}.html">{e(label)}</a>'

    if OUT.exists():
        shutil.rmtree(OUT)
    for d in ("teams", "tournaments", "tournaments/legacy", "players"):
        (OUT / d).mkdir(parents=True)
    (OUT / "style.css").write_text(CSS)
    (OUT / ".nojekyll").write_text("")

    # ---- team pages
    for t in teams:
        diff = t["won"] - t["expected"]
        summary = f'{tourlink(t["tournament_id"], t["event"])}, {e(t["date"])}{f" ({e(t["scene"])})" if t["scene"] else ""}. '
        f = t.get("finish")
        if f and "first" in f:
            summary += (f"<b>Finished {f['label']} of {t['n_teams']} teams</b> "
                        f"({e(f['bracket'])}, {f['in_bracket']}-team knockout). ")
        elif f:
            summary += f"<b>Didn't reach the {f['in_bracket']}-team knockout bracket ({e(f['bracket'])}).</b> "
        elif t["place"]:
            summary += f"<b>Placed {ordinal(t['place'])} of {t['n_teams']} teams.</b> "
        summary += (f"Won {t['won']} of {t['games']} rated games, {abs(diff):.1f} {'more' if diff >= 0 else 'fewer'} "
                    "than the pregame predictions expected. ")
        if t["queen_id"]:
            summary += f"Queen {plink(t['queen_id'], t['queen'])}"
            summary += f" (seat win {pct(t['queen_seat_win'])} now)" if t["queen_seat_win"] else ""
            summary += f"; regular drones average {pct(t['drone_seat_win'])}." if t["drone_seat_win"] else "."
        links = []
        if t["team_url"]:
            links.append(f'<a href="{e(t["team_url"])}">Team on HiveMind ↗</a>')
        if t["tournament_url"]:
            links.append(f'<a href="{e(t["tournament_url"])}">Tournament on HiveMind ↗</a>')
        links += [f'<a href="{e(u)}">Challonge: {e(u.split("//")[-1].replace("challonge.com/", ""))} ↗</a>' for u in t["brackets"]]
        roster = [[plink(m["id"], m["name"], cls="queen" if m["queen"] > m["drone"] else ""),
                   "Roster only" if m["queen"] + m["drone"] == 0 else "Queen and drone" if m["queen"] and m["drone"]
                   else "Queen" if m["queen"] else "Drone",
                   str(m["queen"] or ""), str(m["drone"] or ""), pct(m["seat_win"]) if m["seat_win"] else "–",
                   str(len(player_teams.get(m["id"], [])) or "")] for m in roster_order(t["members"])]
        sims = [[e(s["date"]), tourlink(tid_of[s["key"]], s["event"]),
                 f'<a href="../teams/{team_file(s["key"])}.html">{e(s["name"])}</a>'
                 + (' <span class="pill">same queen</span>' if s["same_queen"] else ""),
                 finish_of(s), e(", ".join(s["shared_names"])), f"{100 * s['overlap']:.0f}%"] for s in t["similar"]]
        # games grouped by opponent: most recently played opponent first, newest game first
        by_opp = defaultdict(list)
        for g, side in games_by_team[t["key"]]:
            by_opp[g["gold_team" if side == "blue" else "blue_team"]].append((g, side))
        opp_rows, opp_blocks = [], []
        for oname, gs in sorted(by_opp.items(), key=lambda kv: max(g["start"] for g, _ in kv[1]), reverse=True):
            gs.sort(key=lambda gs_: gs_[0]["start"], reverse=True)
            opp = team_by_ev.get((gs[0][0]["event"], oname))
            w = sum(1 for g, s in gs if g["blue_won"] == (s == "blue"))
            x = sum(g["p_blue"] if s == "blue" else 1 - g["p_blue"] for g, s in gs)
            olabel = tlink(opp) if opp else e(oname or "—")
            res = f'<span class="{"good" if w > len(gs) - w else "bad" if w < len(gs) - w else ""}">{w}–{len(gs) - w}</span>'
            ofin = finish_of(opp) if opp else ""
            opp_rows.append([olabel, e(gs[0][0]["start"]), res, f"{x:.1f}",
                             f'<span class="{"good" if w - x >= 1 else "bad" if w - x <= -1 else ""}">{w - x:+.1f}</span>', ofin])
            rows_g = []
            for g, side in gs:
                won = g["blue_won"] if side == "blue" else not g["blue_won"]
                p = g["p_blue"] if side == "blue" else 1 - g["p_blue"]
                seats = [g[side][0]] + by_warrior(g[side][1:])
                lineup = ", ".join(plink(x_["id"], x_["name"]) if x_["id"] else "unknown" for x_ in seats)
                rows_g.append([e(g["start"]), f'<span class="pill {side}">{side.title()}</span> {lineup}', e(g["map"]),
                               f'<span class="{"good" if won else "bad"}">{"Won" if won else "Lost"}</span>', pct(p),
                               "Logged in" if g["source"] == "hm" else "Inferred",
                               f'<a href="https://kqhivemind.com/game/{g["id"]}">game {g["id"]}</a>'])
            opp_blocks.append(f'<details><summary>vs {olabel} · {res} · expected {x:.1f} · last {e(gs[0][0]["start"])}</summary>'
                              + table(['When (PT)', 'Lineup (queen first)', 'Map', 'Result', 'Pregame win', 'Lineup', 'HiveMind'],
                                      rows_g, left={0, 1, 2, 5, 6}) + "</details>")
        body = f"""<h1>{e(t['name'])}</h1><p>{summary}</p><div class="links">{''.join(links)}</div>
<h2>Roster</h2>{table(['Player', 'Played', 'Queen games', 'Drone games', 'Current seat win', 'Tournament teams'], roster, left={0, 1})}
<p class="muted">Seat counts come from rated games. Players listed only on the HiveMind roster show no games.</p>
<h2>Similar teams</h2>
<p class="muted">{SIM_NOTE if sims else NO_SIM_NOTE}</p>
{table(['Date', 'Tournament', 'Team', 'Place', 'Shared players', 'Overlap'], sims, left={0, 1, 2, 4}) if sims else ''}
<h2>Opponents</h2>{table(['Opponent', 'Last played (PT)', 'Games', 'Expected wins', 'Wins vs expected', 'Their finish'], opp_rows, left={0, 1})}
<p class="muted">Most recent opponent first. Games is this team's game wins and losses against them; expected wins sum the pregame win probabilities.</p>
<h2>Games by opponent</h2><div class="games">{''.join(opp_blocks)}</div>"""
        (OUT / "teams" / f"{tfile[t['key']]}.html").write_text(page(t["name"], body, 1, updated))

    # ---- tournament pages
    tour_rows = []
    for tid, ts in by_tour.items():
        t0 = ts[0]
        ts = sorted(ts, key=lambda x: (finish_key(x), -x["won"] / max(x["games"], 1)))
        rows = [[finish_of(x), tlink(x), plink(x["queen_id"], x["queen"]) if x["queen_id"] else "–",
                 str(x["games"]), f"{x['won']}–{x['games'] - x['won']}",
                 f'<span class="{"good" if x["won"] - x["expected"] >= 1 else "bad" if x["won"] - x["expected"] <= -1 else ""}">'
                 f"{x['won'] - x['expected']:+.1f}</span>"] for x in ts]
        links = [f'<a href="{e(t0["tournament_url"])}">Tournament on HiveMind ↗</a>'] if t0["tournament_url"] else []
        links += [f'<a href="{e(u)}">Challonge: {e(u.split("//")[-1].replace("challonge.com/", ""))} ↗</a>' for u in t0["brackets"]]
        n_games = sum(x["games"] for x in ts) // 2
        body = f"""<h1>{e(t0['event'])}</h1><p>{e(t0['date'])}{f" · {e(t0['scene'])}" if t0['scene'] else ''} · {t0['n_teams']} teams ({len(ts)} with rated games) · {n_games} rated games</p>
<div class="links">{''.join(links)}</div>
<h2>Teams</h2>{table(['Place', 'Team', 'Queen', 'Games', 'Won', 'Wins vs expected'], rows, left={0, 1, 2})}
<p class="muted">Finish is where the team went out of the knockout bracket (tied places share a range, "Groups" if it didn't reach it), out of every team in the tournament, where the bracket is known. Wins vs expected compares each team's game wins with the sum of its pregame win probabilities.</p>"""
        (OUT / "tournaments" / f"{tid}.html").write_text(page(t0["event"], body, 1, updated))
        winner = next((x for x in ts if x["place"] == 1), None)
        tour_rows.append((t0["date"], [e(t0["date"]), tourlink(tid, t0["event"], 0), e(t0["scene"]), str(t0["n_teams"]),
                                       f'<a href="teams/{tfile[winner["key"]]}.html">{e(winner["name"])}</a>' if winner
                                       else f'{e(bracket_winner[tid])} <span class="muted">(no rated games)</span>' if tid in bracket_winner
                                       else "–"]))

    # ---- player pages
    for pid in sorted(has_page):
        parts = []
        for role in ("queen", "drone"):
            r = rating.get((pid, role))
            if r:
                parts.append(f'<div class="stat">{role.title()} seat win<b>{pct(r["seat_win"])}</b>'
                             f'<span class="muted">{pct(r["seat_win_lo"])}–{pct(r["seat_win_hi"])} · {r["games"]} games · last {e(r["last_played"])}</span></div>')
        ds = stats.get((pid, "drone"))
        if ds and ds.get("first_sw") is not None:
            parts.append(f'<div class="stat">First speed warrior<b>{pct(ds["first_sw"])}</b>'
                         f'<span class="muted">of {ds["stat_games"]} logged drone games · first to take speed {pct(ds.get("first_speed"))} · '
                         f'speed warrior {pct(ds["speed_warrior_share"])} of the time</span></div>')
        al = aliases.get(pid, [])
        al_txt = ""
        if al:
            def where(a):
                return ", ".join(x for x in (a["roster"] and f"{a['roster']} roster{'s' * (a['roster'] > 1)}",
                                             a["sheet"] and f"{a['sheet']} team sheet{'s' * (a['sheet'] > 1)}",
                                             a["login"] and f"{a['login']} login{'s' * (a['login'] > 1)}") if x)
            al_txt = "<p class=\"muted\">Also appears as " + "; ".join(f"{e(a['name'])} ({where(a)})" for a in al) + ".</p>"
        rows = []
        for t, m in sorted(player_teams.get(pid, []), key=lambda tm: tm[0]["date"], reverse=True):
            seat = "Roster only" if m["queen"] + m["drone"] == 0 else "Queen" if m["queen"] >= m["drone"] else "Drone"
            mates = ", ".join(plink(x["id"], x["name"]) for x in roster_order(t["members"]) if x["id"] != pid and x["queen"] + x["drone"] > 0)
            rows.append([e(t["date"]), tourlink(t["tournament_id"], t["event"]), tlink(t, clipped=True), seat, finish_of(t),
                         f"{t['won']}–{t['games'] - t['won']}", mates])
        top3 = sum(1 for t, _ in player_teams.get(pid, []) if t["place"])
        finishes = []
        for t, m in player_teams.get(pid, []):
            if m["queen"] + m["drone"] == 0:
                continue
            d = date.fromisoformat(t["date"][:10])
            fin = finish_of(t)
            finishes.append((d, " · ".join(x for x in (f"{d:%b %-d}", e(t["event"]), e(clip(t["name"])), fin and e(fin),
                                                         f"{t['won']}–{t['games'] - t['won']}") if x)))
        lg = legacy["players"].get(str(pid))
        for h in lg["history"] if lg else []:
            d = date.fromisoformat(h["date"][:10])
            finishes.append((d, f"{d:%b %-d} · {e(h['tournament'])} · {e(clip(h['team']))} · {h['games_won']}–{h['games_lost']}"))
        chart = rating_chart([{"label": role.title(), "role": role, "pts": sorted(history[pid][role])}
                              for role in ("queen", "drone") if history[pid].get(role)], finishes)
        mrows = []
        for b, (n, w, x, v) in sorted(mate_stats[pid].items(), key=lambda kv: -kv[1][0])[:15]:
            if n < 3:
                break
            d, sd = w - x, math.sqrt(v)
            cls = "good" if d >= 2 * sd else "bad" if d <= -2 * sd else ""
            mrows.append([plink(b), str(n), f"{w}–{n - w}", f"{x:.1f}",
                          f'<span class="{cls}">{d:+.1f}</span>', f"±{2 * sd:.1f}"])
        mates_html = (f"<h2>Most frequent teammates</h2>"
                      + table(["Teammate", "Games together", "Record", "Expected wins", "Wins vs expected", "Noise (±2 sd)"],
                              mrows, left={0})
                      + '<p class="muted">Expected wins sum the pregame win probabilities, which already account for both '
                        "players' ratings, so wins vs expected is how the pair did beyond what their ratings predict. "
                        "Colored when it is outside ±2 standard deviations of chance; with 15 teammates shown, about one "
                        "such color is expected by luck alone.</p>") if mrows else ""
        legacy_html = ""
        if lg:
            lrows = [[e(h["date"]), f'<a href="../tournaments/legacy/{e(h["code"])}.html">{e(h["tournament"])}</a>',
                      f'<span title="{e(h["team"])}">{e(clip(h["team"]))}</span>' if clip(h["team"]) != h["team"] else e(h["team"]),
                      e(h["as"]), f"{h['games_won']}–{h['games_lost']}"] for h in sorted(lg["history"], key=lambda h: h["date"], reverse=True)]
            legacy_html = (f"<h2>Before HiveMind (2016–2020)</h2><p class=\"muted\">From the old KQTrueSkill spreadsheets, "
                           f"where this player is listed as {e(' / '.join(lg['names']))}. Record is the team's game wins and losses.</p>"
                           + table(["Date", "Tournament", "Team", "Listed as", "Team games"], lrows, left={0, 1, 2, 3}))
        body = f"""<h1>{e(names.get(pid))}</h1>
<p>{e(scene.get(pid, ''))}{' · ' if scene.get(pid) else ''}{len(rows)} tournament teams · {top3} top-3 finishes · <a href="https://kqhivemind.com/user/{pid}">HiveMind profile ↗</a></p>
{al_txt}<div class="stats">{''.join(parts) or '<p class="muted">Too few games for a rating.</p>'}</div>
<p class="muted">Seat win is the chance this player's team beats an average established team, with everyone else average.</p>
{f'<h2>Rating over time</h2>{chart}<p class="muted">Seat win after each day played; the shaded band is the rating ± one standard deviation. Gaps of six months or more without games are cut out of the time axis. Hover or tap for dates, games and events, plus the player&#39;s tournament finishes (place, record) within {NEARBY_DAYS} days of that day.</p>' if chart else ''}
{mates_html}
<h2>Tournament teams</h2>{table(['Date', 'Tournament', 'Team', 'Seat', 'Place', 'Record', 'Teammates'], rows, left={0, 1, 2, 3}) if rows else '<p class="muted">No tournament teams with rated games.</p>'}
{legacy_html}"""
        (OUT / "players" / f"{pid}.html").write_text(page(names.get(pid, str(pid)), body, 1, updated))

    # ---- pre-HiveMind tournaments (old KQTrueSkill spreadsheets, scripts/legacy_import.py)
    legacy_rows = []
    for lt in legacy["tournaments"]:
        if not lt["teams"]:
            continue
        rows = []
        for t in lt["teams"]:
            mem = ", ".join(plink(m["id"], m["name"], depth=2) if m["id"] in has_page else e(m["name"]) for m in t["members"])
            q = legacy_queen.get((lt["code"], t["name"]))
            qcell = f'{e(q["queen"])} <span class="muted">{float(q["p_queen"]):.0%}</span>' if q else "–"
            rows.append([e(t["name"]), qcell, f"{t['sets_won']}–{t['sets_lost']}", f"{t['games_won']}–{t['games_lost']}", mem])
        srows = [[e(x["date"]), e(x["bracket"]), e(x["team1"]), f"{x['w1']}–{x['w2']}", e(x["team2"])] for x in lt["sets"]]
        n_linked = sum(1 for t in lt["teams"] for m in t["members"] if m["id"] in has_page)
        n_members = sum(len(t["members"]) for t in lt["teams"])
        dates = lt["start"] + (f" to {lt['end']}" if lt["end"] and lt["end"] != lt["start"] else "")
        body = f"""<h1>{e(lt['name'])}</h1><p>{e(dates)}{f" · {e(lt['scene'])}" if lt['scene'] else ''} · {len(lt['teams'])} teams · {len(lt['sets'])} sets · {n_linked} of {n_members} roster spots linked to a current player page</p>
<p class="muted">Before HiveMind: rosters and set scores from the old KQTrueSkill spreadsheets (2016–2020). Teams are ordered by game win rate; there are no placements or per-game details.</p>
<h2>Teams</h2>{table(['Team', 'Likely queen', 'Sets', 'Games', 'Roster (as listed)'], rows, left={0, 1, 4})}
<p class="muted">The sheets don't say who queened. The likely queen and its probability come from listing order, the player's other old teams and, for players with a HiveMind account, how often they queen there.</p>
<h2>Sets</h2>{table(['Date', 'Bracket', 'Team', 'Score', 'Team'], srows, left={0, 1, 2, 4})}"""
        (OUT / "tournaments" / "legacy" / f"{lt['code']}.html").write_text(page(lt["name"], body, 2, updated))
        best = lt["teams"][0]
        legacy_rows.append([e(lt["start"]), f'<a href="tournaments/legacy/{e(lt["code"])}.html">{e(lt["name"])}</a>', e(lt["scene"]),
                            str(len(lt["teams"])), e(best["name"])])
    legacy_rows.reverse()

    # ---- index
    cutoff = (date.fromisoformat(updated) - timedelta(days=365)).isoformat()
    boards, top_sw = [], {}
    for role in ("queen", "drone"):
        rs = sorted((p for p in ratings if p["role"] == role and p["games"] >= MIN_BOARD_GAMES and p["last_played"] >= cutoff
                     and p["id"] in has_page), key=lambda p: -p["seat_win_lo"])[:50]
        top_sw[role] = max((p["seat_win"] for p in rs[:5]), default=None)
        boards.append(f"<div><h2>{'Queens' if role == 'queen' else 'Drones'}</h2>" + table(
            ["#", "Player", "Scene", "Seat win", "Range", "Games"],
            [[str(i), plink(p["id"], depth=0), e(p["scene"]), pct(p["seat_win"]),
              f'{pct(p["seat_win_lo"])}–{pct(p["seat_win_hi"])}', str(p["games"])] for i, p in enumerate(rs, 1)],
            left={0, 1, 2}) + "</div>")
    tour_rows.sort(key=lambda r: r[0], reverse=True)
    body = f"""<h1>KQ Ratings</h1>
<p>Separate queen and drone ratings for Killer Queen players, from {ratings_doc['games']:,} HiveMind games: fully logged-in games plus tournament games whose lineups were inferred from team rosters. Ratings start from {ratings_doc['sources'].get('legacy', 0):,} games of 2016–2020 tournaments (see <a href="#before-hivemind">Before HiveMind</a>). Ranked by the low end of each player's seat win range (players with {MIN_BOARD_GAMES}+ games in the role who played in the past year).</p>
<div class="card note"><h2>Reading seat win</h2>
<p><b>Seat win</b> is the chance a team wins a game with this player in that seat, when the other four teammates and all five opponents are average established players. 50% is average. A 65% drone, dropped into an otherwise even game, makes their team a 65–35 favorite on their own.</p>
<p>It is not the player's win rate: it credits or discounts each result by the strength of the teammates and opponents, so a strong player on a weak team can rate well while losing often, and the reverse.</p>
<p>Queens and drones are rated separately, and a queen swings far more games than any one drone: the best queens are near {pct(top_sw.get('queen'))} while the best drones are near {pct(top_sw.get('drone'))}. Compare queens with queens and drones with drones.</p>
<p>The <b>range</b> is the rating plus or minus one standard deviation, so there is about a two-in-three chance the player's true seat win is inside it. It narrows as they play more and widens a little while they are away. The tables rank by the low end, so a few lucky games aren't enough to reach the top.</p></div>
<div class="grid2">{''.join(boards)}</div>
<h2 id="tournaments">Tournaments</h2>
<input type="search" placeholder="Filter tournaments" data-filter="#tour-table" aria-label="Filter tournaments">
{table(['Date', 'Tournament', 'Scene', 'Teams', 'Winner'], [r for _, r in tour_rows], 'tour-table', left={0, 1, 2, 4})}
<h2 id="before-hivemind">Before HiveMind (2016–2020)</h2>
<p class="muted">Set results and rosters from the old KQTrueSkill spreadsheets. These {ratings_doc['sources'].get('legacy', 0):,} games feed the ratings above as a warm start (with an inferred queen per team), but they are never scored.</p>
{table(['Date', 'Tournament', 'Scene', 'Teams', 'Best game record'], legacy_rows, 'legacy-table', left={0, 1, 2, 4})}"""
    (OUT / "index.html").write_text(page("Leaderboard", body, 0, updated).replace('href="../', 'href="'))

    # How it works (site_src/how_it_works.html): the one explainer page, public as written
    doc = Path("site_src/how_it_works.html").read_text()
    (OUT / "method.html").write_text(page("How it works", doc, 0, updated).replace('href="../', 'href="'))
    # the former separate Methodology page now lives in How it works
    (OUT / "methodology.html").write_text('<!doctype html><meta charset="utf-8"><title>How it works</title>'
                                          '<meta http-equiv="refresh" content="0; url=method.html">'
                                          '<link rel="canonical" href="method.html"><a href="method.html">How it works</a>')
    n = sum(1 for _ in OUT.rglob("*.html"))
    size = sum(f.stat().st_size for f in OUT.rglob("*") if f.is_file()) / 1e6
    print(f"wrote {OUT}/: {n} pages ({len(teams)} teams, {len(by_tour)} tournaments, {len(has_page)} players), {size:.1f} MB")


if __name__ == "__main__":
    main()
