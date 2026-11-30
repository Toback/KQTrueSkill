"""Infer who queened each 2016-2020 team in the old spreadsheets; write data/legacy_queens.csv.

The old rosters don't mark the queen. A small EM model combines three kinds of evidence:
  - listing position: a prior weight per roster slot, fit on "labeled" teams (exactly one
    member later queens mostly on HiveMind; that member is taken as the queen)
  - the player's queen propensity pi_p, learned across all of their old teams
  - for players linked to a HiveMind account: their later queen/drone seat counts, capped at
    HM_CAP games so a long HiveMind career doesn't drown out the old teams
Each team has exactly one queen:  P(queen = p) ∝ slot_weight[pos(p)] * pi_p / (1 - pi_p).
M-step: pi_p = (A + hm_queen_p + Σ P(queen of t = p)) / (A + B + hm_games_p + teams_p).
(Learning the slot weights by EM as well collapses onto the first slot.)

Validation, 5-fold over the labeled teams: slot weights from the other folds, no HiveMind
evidence at all (it is where the labels come from).

Rows with source "manual" in data/legacy_queens.csv are kept as written and pin that team's
queen (probability 1) during fitting.

    python scripts/legacy_queens.py      (after scripts/legacy_import.py)
"""

from __future__ import annotations

import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import load_games  # noqa: E402
from kqtrueskill.legacy import LINKS, QUEENS, load_old  # noqa: E402
from kqtrueskill.tournament import load_tournament_games  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
A, B = 0.5, 2.0       # Beta prior on queen propensity (mean 0.2: one queen in five)
HM_CAP = 20
SLOTS = 5             # slots 0-3 individually, 4+ pooled
ITERS = 100


def hm_seat_counts() -> dict[int, tuple[int, int]]:
    """HiveMind-era (queen games, drone games) per account."""
    hm = load_games()
    tourn, _ = load_tournament_games()
    ids = {g.id for g in hm}
    c: dict[int, Counter] = defaultdict(Counter)
    for g in hm + [g for g in tourn if g.id not in ids]:
        for t in (g.blue, g.gold):
            for u, role in t.members():
                c[u][role] += 1
    return {u: (x["queen"], x["drone"]) for u, x in c.items()}


def fit(teams: list[list[str]], hm: dict[str, tuple[float, float]], pinned: dict[int, str],
        slot: np.ndarray) -> tuple[list[np.ndarray], dict[str, float]]:
    """teams: member names in listing order. Returns (posterior over members per team, pi)."""
    names = sorted({p for t in teams for p in t})
    n_teams = Counter(p for t in teams for p in t)
    pi = {p: A / (A + B) for p in names}
    for _ in range(ITERS):
        post = []
        for i, t in enumerate(teams):
            if i in pinned:
                post.append(np.array([float(p == pinned[i]) for p in t]))
                continue
            w = np.array([slot[min(k, SLOTS - 1)] * pi[p] / (1 - pi[p]) for k, p in enumerate(t)])
            post.append(w / w.sum())
        got = Counter()
        for t, r in zip(teams, post):
            for p, x in zip(t, r):
                got[p] += x
        for p in names:
            q, d = hm.get(p, (0.0, 0.0))
            pi[p] = (A + q + got[p]) / (A + B + q + d + n_teams[p])
    return post, pi


def slot_weights(teams: list[list[str]], truth: dict[int, str], idx) -> np.ndarray:
    """Queen rate per listing slot on labeled teams (add-one smoothed), relative to slot 0."""
    hit, n = np.ones(SLOTS), np.full(SLOTS, 2.0)
    for i in idx:
        k = teams[i].index(truth[i])
        for j in range(len(teams[i])):
            n[min(j, SLOTS - 1)] += 1
        hit[min(k, SLOTS - 1)] += 1
    w = hit / n
    return w / w[0]


def main() -> None:
    _, rosters, sets = load_old()
    played = set(zip(sets.code, sets.team1)) | set(zip(sets.code, sets.team2))
    keys, teams = [], []
    for (code, team), g in rosters.groupby(["code", "team"], sort=False):
        if len(g) >= 5 and (code, team) in played:
            keys.append((code, team))
            teams.append(list(g.player))

    links = pd.read_csv(LINKS).dropna(subset=["user_id"])
    link = dict(zip(links.old_name, links.user_id.astype(int)))
    seats = hm_seat_counts()
    hm = {}
    for p, u in link.items():
        q, d = seats.get(u, (0, 0))
        if q + d:
            s = min(1.0, HM_CAP / (q + d))
            hm[p] = (q * s, d * s)

    manual = pd.DataFrame()
    if QUEENS.exists():
        old = pd.read_csv(QUEENS)
        manual = old[old.source == "manual"]
    man = {(r.code, r.team): r.queen for r in manual.itertuples()}
    pinned = {i: man[k] for i, k in enumerate(keys) if k in man}

    # validation: no HiveMind evidence at all, scored against later HiveMind queens
    truth = {}
    for i, t in enumerate(teams):
        qs = [p for p in t if p in hm and sum(hm[p]) >= 5 and hm[p][0] / sum(hm[p]) > 0.5]
        if len(qs) == 1:
            truth[i] = qs[0]
    lab = np.array(sorted(truth))
    fold = np.arange(len(lab)) % 5
    np.random.default_rng(0).shuffle(fold)
    hits = Counter()
    for f in range(5):
        w = slot_weights(teams, truth, lab[fold != f])
        test = lab[fold == f]
        post_slot = [np.array([w[min(k, SLOTS - 1)] for k in range(len(teams[i]))]) for i in test]
        post_em, _ = fit(teams, {}, {}, w)
        for i, ps in zip(test, post_slot):
            hits["first"] += teams[i][0] == truth[i]
            hits["slot"] += teams[i][int(np.argmax(ps))] == truth[i]
            hits["em"] += teams[i][int(np.argmax(post_em[i]))] == truth[i]
            hits["ll_em"] += -np.log2(post_em[i][teams[i].index(truth[i])])
    acc = {k: hits[k] / len(lab) for k in ("first", "slot", "em")}

    slot = slot_weights(teams, truth, lab)
    post, pi = fit(teams, hm, pinned, slot)
    rows = []
    for i, (k, t) in enumerate(zip(keys, teams)):
        order = np.argsort(-post[i], kind="stable")
        q, r2 = t[order[0]], t[order[1]]

        def why(p):
            parts = [f"listed {t.index(p) + 1}"]
            if p in hm:
                parts.append(f"HiveMind queen {hm[p][0] / sum(hm[p]):.0%}")
            parts.append(f"propensity {pi[p]:.2f}")
            return ", ".join(parts)
        rows.append({"code": k[0], "team": k[1], "queen": q, "p_queen": round(float(post[i][order[0]]), 3),
                     "runner_up": r2, "p_runner_up": round(float(post[i][order[1]]), 3),
                     "evidence": why(q), "source": "manual" if i in pinned else "inferred"})
    out = pd.DataFrame(rows)
    if len(manual):  # hand-set rows stay exactly as written (who said so, when)
        keep = manual.set_index(["code", "team"])
        idx = out.set_index(["code", "team"]).index.isin(keep.index)
        out.loc[idx, :] = keep.loc[out[idx].set_index(["code", "team"]).index].reset_index().values
    out.to_csv(QUEENS, index=False)

    conf = out.p_queen
    lines = ["# Inferred queens for the 2016–2020 teams", "",
             f"{len(out)} teams; {(out.source == 'manual').sum()} set by hand in data/legacy_queens.csv.", "",
             f"Slot weights (queen rate per listing slot, relative to first-listed, slots 5+ pooled): "
             + ", ".join(f"{w:.2f}" for w in slot) + ".", "",
             "## Check without HiveMind evidence (5-fold)", "",
             f"{len(truth)} teams have exactly one member who later queens mostly on HiveMind (5+ games); "
             "that member is taken as the queen. Old-sheet evidence only:", "",
             "| Rule | Right |", "|---|---|",
             f"| First-listed | {acc['first']:.0%} |",
             f"| Slot weights alone | {acc['slot']:.0%} |",
             f"| Slot weights + the player's other old teams (EM) | {acc['em']:.0%} (log loss {hits['ll_em'] / len(lab):.2f}) |", "",
             "## Confidence of the final assignment", "",
             "| P(queen) | Teams |", "|---|---|"]
    for lo, hi in [(0.9, 1.01), (0.8, 0.9), (0.6, 0.8), (0.4, 0.6), (0, 0.4)]:
        lines.append(f"| {lo:.1f}–{min(hi, 1):.1f} | {((conf >= lo) & (conf < hi)).sum()} |")
    lines += ["", f"First-listed member chosen for {np.mean([r.queen == teams[i][0] for i, r in enumerate(out.itertuples())]):.0%} of teams.", ""]
    (ROOT / "results/legacy_queens.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
