"""Queen strength as of each draft vs. final: does the captain/queen order follow it, and who has no history?

    ~/envs/pytorch/bin/python scripts/queen_history_check.py
writes results/queen_history_check.{md,csv}.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

from kqtrueskill.data import DEFAULT_DATA_DIR, load_games, read_hivemind  # noqa: E402
from kqtrueskill.raters import WengLin, sigmoid  # noqa: E402
from kqtrueskill.tournament import DEFAULT_SHEETS_DIR, _load_rosters, load_tournament_games  # noqa: E402
import infer_camp_draft as icd  # noqa: E402

EVENTS = {"BB Remix 2021": "2021-11-05", "Camp KQ 2024": "2024-07-27", "Camp KQ 2026": "2026-08-01"}


def snapshot(r, count):
    est = [r.var[m] for m in r.var if count[m] >= 20]
    v_ref = float(np.median(est)) if est else 0.25
    c = math.sqrt(2 * (r.w_q ** 2 + 4) * (v_ref + r.tau2) + 2 * r.BETA ** 2)
    return {m[0]: (round(sigmoid(r.w_q * mu / c), 3), count[m]) for m, mu in r.mu.items() if m[1] == "queen"}


def main():
    params = json.load(open(ROOT / "results/ratings.json"))["params"]
    hm = load_games()
    tourn, _ = load_tournament_games()
    ids = {g.id for g in hm}
    games = sorted(hm + [g for g in tourn if g.id not in ids], key=lambda g: (g.start, g.id))
    first_game = games[0].start
    r = WengLin(**params)
    count = Counter()
    cut = sorted((pd.Timestamp(d, tz="UTC"), e) for e, d in EVENTS.items())
    snaps, k = {}, 0
    for g in games:
        while k < len(cut) and g.start >= cut[k][0]:
            snaps[cut[k][1]] = snapshot(r, count); k += 1
        r.update(g)
        for team in (g.blue, g.gold):
            for m in team.members():
                count[m] += 1
    final = snapshot(r, count)
    while k < len(cut):
        snaps[cut[k][1]] = final; k += 1

    rating, by_name, roles = icd.load_ratings()
    rows = []
    # BB Remix captains
    df, *_ = icd.bb_validation(rating, by_name, roles)
    for c in df[df.is_captain == "1"].drop_duplicates("captain").itertuples():
        rows.append(("BB Remix 2021", int(c.captain_slot), c.captain, int(c.id) if pd.notna(c.id) else None, c.match))
    # Camp queens, slot = order from the final-rating inference
    camp = pd.read_csv(ROOT / "results/camp_draft_inferred.csv")
    ug = read_hivemind("usergame.csv", usecols=["user_id", "name"])
    rosters = _load_rosters(DEFAULT_SHEETS_DIR, ug)
    for tour, label, sheet in ((431, "Camp KQ 2024", DEFAULT_SHEETS_DIR / "sheets/2024-camp-kq/Teams_and_pools.csv"),
                               (863, "Camp KQ 2026", None)):
        for tname, cap, mem in icd.camp_teams(rosters, tour, sheet):
            q = camp[(camp.tournament == label) & (camp.team == tname) & (camp["round"].astype(str) == "0")].iloc[0]
            hint = []
            for n, s, p in mem:
                if icd.norm_name(n) == icd.norm_name(q.player) and p and p.get("user"):
                    hint = [int(p["user"])]
            i, how = icd.resolve(q.player, "", by_name, hint, tour)
            rows.append((label, None, q.player, i, how))

    out = []
    for ev, slot, name, i, how in rows:
        asof = snaps[ev].get(i) if i is not None else None
        fin = final.get(i) if i is not None else None
        role = roles.get(i, {}) if i is not None else {}
        out.append(dict(event=ev, captain_slot=slot, queen=name, id=i, match=how,
                        queen_games_before=asof[1] if asof else 0, seat_win_before=asof[0] if asof else None,
                        queen_games_final=fin[1] if fin else 0, seat_win_final=fin[0] if fin else None,
                        hm_queen_games_all_time=role.get("queen_games", 0), hm_drone_games_all_time=role.get("drone_games", 0)))
    o = pd.DataFrame(out)
    o.to_csv(ROOT / "results/queen_history_check.csv", index=False)

    md = [f"# Queen history check", "", f"Rating stream starts {first_game:%Y-%m-%d}; ratings replayed to each event's start date.", ""]
    for ev, g in o.groupby("event", sort=False):
        md += [f"## {ev}", ""]
        if ev == "BB Remix 2021":
            for col in ("seat_win_before", "seat_win_final"):
                h = g.dropna(subset=[col])
                h = h[h[col.replace("seat_win", "queen_games")] > 0]
                rho = h.captain_slot.corr(h[col], method="spearman") if len(h) > 2 else float("nan")
                md.append(f"- Spearman(captain slot, {col}) = {rho:.2f} over {len(h)} captains with queen games")
        else:
            h = g[(g.queen_games_before > 0) & (g.queen_games_final > 0)]
            rho = h.seat_win_before.corr(h.seat_win_final, method="spearman") if len(h) > 2 else float("nan")
            md.append(f"- {len(h)} queens rated both before and final; Spearman(before, final) = {rho:.2f}")
        none = g[g.queen_games_before == 0]
        md.append(f"- No queen games before the event ({len(none)}/{len(g)}): " + ", ".join(
            f"{r.queen} (final {r.queen_games_final}, HM queen {r.hm_queen_games_all_time}, match {r.match})" for r in none.itertuples()))
        md.append("")
        md += ["| slot | queen | games before | seat_win before | games final | seat_win final |", "|---|---|---|---|---|---|"]
        for r in g.sort_values(["captain_slot", "seat_win_before"], na_position="first").itertuples():
            md.append(f"| {'' if pd.isna(r.captain_slot) else int(r.captain_slot)} | {r.queen} | {r.queen_games_before} | "
                      f"{'' if pd.isna(r.seat_win_before) else r.seat_win_before} | {r.queen_games_final} | "
                      f"{'' if pd.isna(r.seat_win_final) else r.seat_win_final} |")
        md.append("")
    (ROOT / "results/queen_history_check.md").write_text("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
