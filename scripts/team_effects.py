"""Do team composition effects add to Weng-Lin? Scene mixing, unfamiliar pairs, shot calling.

Starts from each rated game's pregame Weng-Lin probability (results/games.json,
predict-then-update) and learns, online and in time order, a correction:

    z = a * logit(p_wl) + b + w . (x_blue - x_gold) + (S_blue - S_gold)

x are team features built only from games before this one:
  cross_scene  share of teammate pairs from different home scenes. A player's home
               scene is the scene of the cabinets they played league games on,
               decayed with a one-year half-life (cabinet scene = majority scene
               label of its players), falling back to their HiveMind scene label.
  fam          mean over teammate pairs of log(1 + games played on the same side
               before), counted over every logged-in HiveMind game plus inferred
               tournament lineups.
  new_pairs    share of teammate pairs with fewer than 3 games together.
  qfam         mean log(1 + games together) over the queen-drone pairs.

S is a team's shot calling: each player has a latent c (start 0, L2 pull to 0) and
the team gets the soft maximum over its known players, tau * log(mean(exp(c/tau))).
Small tau means one good caller is enough (best member counts); large tau
approaches the mean, which is just an extra additive per-player term and is the
control: if shot calling is real and "at least one" shaped, small tau should win.

Hyperparameters are chosen on games before --test-start, and every model is
scored on games from --test-start on, with 95% block-bootstrap intervals over
cabinet-days. Writes results/team_effects.md and results/shot_calling.csv.

    python scripts/team_effects.py --limit 3000     # smoke test
    python scripts/team_effects.py
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import read_hivemind  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff  # noqa: E402

FEATURES = ["cross_scene", "fam", "new_pairs", "qfam"]
SOFT_TAUS = [0.15, 0.5, 1.0, 2.0]
FAM_MEAN = 3.5  # typical team familiarity (mean log(1 + games together) over teammate pairs)
HALF_LIFE_DAYS = 365.0
SEAT_COLS = {"blue": 0, "gold": 1}


def logit(p):
    p = min(max(p, 1e-6), 1 - 1e-6)
    return math.log(p / (1 - p))


# ---------------------------------------------------------------- features ----

def build_features(limit: int | None = None):
    """Rated games in time order with base logit, label, known lineups and team features."""
    rated = json.load(open("results/games.json"))
    g = read_hivemind("game.csv", usecols=["id", "start_time", "cabinet_id", "tournament_match_id"])
    g["t"] = (pd.to_datetime(g.start_time, utc=True, format="mixed") - pd.Timestamp("1970-01-01", tz="UTC")) \
        .dt.total_seconds() / 86400  # days
    t_of = dict(zip(g.id.astype(int), g.t))
    cab_of = dict(zip(g.id.astype(int), g.cabinet_id))
    tourn = set(g.id[g.tournament_match_id.notna()].astype(int))
    ug = read_hivemind("usergame.csv", usecols=["game_id", "position_id", "user_id", "scene"]).dropna(subset=["user_id"])
    ug = ug[ug.game_id.isin(t_of.keys())]
    ug["user_id"] = ug.user_id.astype(int)
    label = ug.dropna(subset=["scene"]).query("scene != ''").groupby("user_id").scene.first().to_dict()
    ug["cab"] = ug.game_id.map(cab_of)
    cab_scene = ug.assign(s=ug.user_id.map(label)).dropna(subset=["s"]).groupby("cab").s \
        .agg(lambda s: s.value_counts().index[0]).to_dict()

    # first speed warrior per team (results/seat_roles.parquet): gid -> [(user, was first)] for drone seats
    # on teams that had a speed warrior
    sr = pd.read_parquet("results/seat_roles.parquet", columns=["game_id", "position_id", "first_sw_s"])
    sr["team"] = sr.position_id % 2
    first = sr.groupby(["game_id", "team"]).first_sw_s.transform("min")
    sr = sr.assign(first=(sr.first_sw_s == first))[first.notna()]
    seat_user = {(int(a), int(b)): int(u) for a, b, u in ug[["game_id", "position_id", "user_id"]].itertuples(index=False)}
    fsw_events = defaultdict(list)
    for gid, pos, fl in sr[["game_id", "position_id", "first"]].itertuples(index=False):
        u = seat_user.get((int(gid), int(pos)))
        if u is not None:
            fsw_events[int(gid)].append((u, bool(fl)))
    n_sw, n_first = Counter(), Counter()

    def fsw_share(u: int) -> float:
        """Smoothed share of a player's earlier drone games (on teams with a speed warrior) where they were first."""
        return (n_first[u] + 0.25 * 4) / (n_sw[u] + 4)

    rated_ids = {int(r["id"]) for r in rated}
    tourn_rated = {int(r["id"]) for r in rated if r["source"] == "tournament"}
    # co-play events: (t, game id, side -> user ids, cabinet scene or None if a tournament game)
    events = {}
    for gid, side_users in ug.assign(side=np.where(ug.position_id % 2 == 0, "blue", "gold")) \
            .groupby(["game_id", "side"]).user_id:
        gid, side = int(gid[0]), gid[1]
        if gid in tourn_rated:
            continue  # its inferred lineup is used instead
        events.setdefault(gid, {})[side] = sorted(set(side_users))
    for r in rated:
        if r["source"] == "tournament":
            events[int(r["id"])] = {s: sorted({x["id"] for x in r[s] if x["id"] and x["id"] > 0}) for s in ("blue", "gold")}
    order = sorted(events, key=lambda gid: (t_of[gid], gid))

    rated_by_id = {int(r["id"]): r for r in rated}
    pair = Counter()
    scene_score: dict[int, dict[str, float]] = defaultdict(dict)
    scene_t: dict[int, float] = {}
    rows = []

    def home(u: int, t: float) -> str | None:
        sc = scene_score.get(u)
        if sc:
            return max(sc, key=sc.get)
        return label.get(u)

    for gid in order:
        t = t_of[gid]
        if gid in rated_ids:
            r = rated_by_id[gid]
            feats, lineup, lev = {}, {}, {}
            for side in ("blue", "gold"):
                ids = [x["id"] for x in r[side]]
                known = [u for u in ids if u is not None and u > 0]
                lineup[side] = known
                lev[side] = [None if (i == 0) else fsw_share(u) for i, u in enumerate(ids) if u is not None and u > 0]
                pairs = list(itertools.combinations(sorted(known), 2))
                n = [pair[p] for p in pairs]
                hs = [home(u, t) for u in known]
                sp = [(a, b) for a, b in itertools.combinations(hs, 2) if a and b]
                q = ids[0] if ids[0] is not None and ids[0] > 0 else None
                qn = [pair[tuple(sorted((q, d)))] for d in known if q and d != q]
                feats[side] = {
                    "cross_scene": sum(a != b for a, b in sp) / len(sp) if sp else 0.0,
                    "fam": float(np.mean(np.log1p(n))) if n else 0.0,
                    "new_pairs": float(np.mean([c < 3 for c in n])) if n else 0.0,
                    "qfam": float(np.mean(np.log1p(qn))) if qn else 0.0,
                    "scenes": len({h for h in hs if h}),
                }
            rows.append({"id": gid, "t": t, "y": float(r["blue_won"]), "base": logit(r["p_blue"]),
                         "source": r["source"], "event": r["event"], "session": f"{r['cabinet']}|{r['start'][:10]}",
                         "blue": lineup["blue"], "gold": lineup["gold"], "blue_fsw": lev["blue"], "gold_fsw": lev["gold"],
                         **{f"{s}_{k}": v for s in ("blue", "gold") for k, v in feats[s].items()}})
            if limit and len(rows) >= limit:
                break
        # update history with this game
        for u, fl in fsw_events.get(gid, ()):
            n_sw[u] += 1
            n_first[u] += fl
        cs = cab_scene.get(cab_of.get(gid)) if gid not in tourn else None
        for side, users in events[gid].items():
            for p in itertools.combinations(sorted(users), 2):
                pair[p] += 1
            if cs:
                for u in users:
                    sc = scene_score[u]
                    if sc:
                        decay = 0.5 ** ((t - scene_t[u]) / HALF_LIFE_DAYS)
                        for k in sc:
                            sc[k] *= decay
                    sc[cs] = sc.get(cs, 0.0) + 1.0
                    scene_t[u] = t
    return pd.DataFrame(rows)


# ------------------------------------------------------------------- model ----

def run(df: pd.DataFrame, feats: list[str], lr_w: float, lr_c: float, lam: float, taus: tuple = (),
        kappa: float = 0.0, beta: float = 0.0):
    """Online Adagrad on log loss. Each tau in `taus` is one per-player latent pooled over the team with
    that soft-max temperature (inf = mean). With kappa > 0 the soft-max (shot calling) terms are scaled
    by 1 + kappa * (FAM_MEAN - team familiarity), floored at 0: a caller matters more on a team whose
    players haven't played together. With beta > 0 the mean (extra) term weights each drone by
    1 + beta * (4 * first-speed-warrior share - 1): a drone who usually takes the first speed warrior
    gets more of the credit and blame (share 0.25, the even split, keeps weight 1; queens keep 1).
    Returns pregame probabilities, weights and the latents."""
    X = np.stack([df[f"blue_{f}"].to_numpy() - df[f"gold_{f}"].to_numpy() for f in feats], 1) if feats \
        else np.zeros((len(df), 0))
    w = np.zeros(2 + len(feats))
    w[0] = 1.0  # a (scale on the Weng-Lin logit), b, feature weights
    gw = np.full_like(w, 1e-8)
    cs = [defaultdict(float) for _ in taus]
    gcs = [defaultdict(lambda: 1e-8) for _ in taus]
    p_out = np.empty(len(df))
    base, y = df.base.to_numpy(), df.y.to_numpy()
    blues, golds = df.blue.tolist(), df.gold.tolist()
    lev = {side: [[1.0 if s is None else max(0.05, 1 + beta * (4 * s - 1)) for s in row] for row in df[f"{side}_fsw"]]
           for side in ("blue", "gold")}
    scale_b = np.maximum(0.0, 1 + kappa * (FAM_MEAN - df.blue_fam.to_numpy()))
    scale_g = np.maximum(0.0, 1 + kappa * (FAM_MEAN - df.gold_fam.to_numpy()))

    def team(ids, c, tau, weights=None):
        if not ids:
            return 0.0, {}
        v = np.array([c[u] for u in ids])
        if tau == math.inf:
            wts = np.ones(len(ids)) if weights is None else np.array(weights)
            return float(wts @ v / len(ids)), {u: float(x) / len(ids) for u, x in zip(ids, wts)}
        m = v.max()
        e = np.exp((v - m) / tau)
        return float(m + tau * math.log(e.mean())), {u: float(x) for u, x in zip(ids, e / e.sum())}

    for i in range(len(df)):
        parts = []
        for c, tau in zip(cs, taus):
            kb, kg = (scale_b[i], scale_g[i]) if tau != math.inf else (1.0, 1.0)
            wb, wg = (lev["blue"][i], lev["gold"][i]) if tau == math.inf else (None, None)
            (sb, db), (sg, dg) = team(blues[i], c, tau, wb), team(golds[i], c, tau, wg)
            parts.append(((kb * sb, {u: kb * v for u, v in db.items()}), (kg * sg, {u: kg * v for u, v in dg.items()})))
        xi = np.concatenate([[base[i], 1.0], X[i]])
        z = float(w @ xi) + sum(sb - sg for (sb, _), (sg, _) in parts)
        p = 1 / (1 + math.exp(-z))
        p_out[i] = p
        err = p - y[i]
        gr = err * xi
        gr[2:] += lam * w[2:]
        gw += gr * gr
        w -= lr_w * gr / np.sqrt(gw)
        for c, gc, ((_, db), (_, dg)) in zip(cs, gcs, parts):
            for d, sign in ((db, 1.0), (dg, -1.0)):
                for u, share in d.items():
                    g_ = sign * err * share + lam * c[u]
                    gc[u] += g_ * g_
                    c[u] -= lr_c * g_ / math.sqrt(gc[u])
    return p_out, w, [dict(c) for c in cs]


def ll(p, y):
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return -(y * np.log2(p) + (1 - y) * np.log2(1 - p))  # bits


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--test-start", default="2024-01-01")
    args = ap.parse_args()
    df = build_features(args.limit)
    test_t = (pd.Timestamp(args.test_start, tz="UTC") - pd.Timestamp("1970-01-01", tz="UTC")).total_seconds() / 86400
    if args.limit:
        test_t = float(df.t.quantile(0.5))
    tune, test = (df.t < test_t).to_numpy(), (df.t >= test_t).to_numpy()
    y = df.y.to_numpy()
    print(f"{len(df)} rated games; tune {tune.sum()}, test {test.sum()}", flush=True)

    variants = {
        "Weng-Lin as is": None,
        "+ recalibration": ([], [()]),
        "+ scene and familiarity": (FEATURES, [()]),
        "+ per-player extra term (mean, control)": (FEATURES, [(math.inf,)]),
        "+ shot calling, best caller counts (soft max)": (FEATURES, [(t,) for t in SOFT_TAUS]),
        "+ extra term and shot calling (both)": (FEATURES, [(math.inf, t) for t in SOFT_TAUS]),
        "+ both, caller matters more on unfamiliar teams": (FEATURES, [(math.inf, t) for t in SOFT_TAUS], [0.25, 0.5, 1.0]),
        "+ extra term, first speed warrior gets more credit/blame": (FEATURES, [(math.inf,)], [0.0], [0.25, 0.5, 1.0]),
    }
    grid_w, grid_c, grid_l = [0.01, 0.03, 0.1], [0.05, 0.15, 0.4], [0.0, 0.01]
    results, best_runs = {}, {}
    for name, spec in variants.items():
        if spec is None:
            p = 1 / (1 + np.exp(-df.base.to_numpy()))
            results[name] = (p, {})
            continue
        feats, taus = spec[:2]
        kappas = spec[2] if len(spec) > 2 else [0.0]
        betas = spec[3] if len(spec) > 3 else [0.0]
        best = None
        for lr_w, tau, kappa, beta in itertools.product(grid_w, taus, kappas, betas):
            for lr_c, lam in (itertools.product(grid_c, grid_l) if tau else [(0.0, grid_l[0]), (0.0, grid_l[1])]):
                p, w, c = run(df, feats, lr_w, lr_c, lam, tau, kappa, beta)
                score = ll(p[tune], y[tune]).mean()
                if best is None or score < best[0]:
                    best = (score, dict(lr_w=lr_w, lr_c=lr_c, lam=lam, taus=tau, kappa=kappa, beta=beta), p, w, c)
        results[name] = (best[2], best[1])
        best_runs[name] = best
        print(f"  {name}: tune LL {best[0]:.4f} with {best[1]}", flush=True)

    sessions = df.session.to_numpy()
    ref = results["Weng-Lin as is"][0]
    src = df.source.to_numpy()
    lines = ["# Team composition effects on top of Weng-Lin", "",
             f"Online correction to each game's pregame Weng-Lin probability; settings chosen on {tune.sum()} games "
             f"before {args.test_start}, scored on the {test.sum()} games after. Δ is against Weng-Lin as is, with a "
             "95% bootstrap interval over cabinet-days. Lower is better.", "",
             "| Model | Settings | Test LL | Δ [95% CI] | Logged-in Δ | Tournament Δ |", "|---|---|---|---|---|---|"]
    for name, (p, params) in results.items():
        cells = []
        for m in (test, test & (src == "hm"), test & (src == "tournament")):
            a, b = ll(p[m], y[m]), ll(ref[m], y[m])
            d, lo, hi = block_bootstrap_diff(a, b, sessions[m])
            cells.append((a.mean(), d, lo, hi, m.sum()))
        (a0, d0, lo0, hi0, n0) = cells[0]
        sub = lambda c: f"{c[1]:+.4f} [{c[2]:+.4f}, {c[3]:+.4f}] (n={c[4]})"  # noqa: E731
        lines.append(f"| {name} | {params or '—'} | {a0:.4f} | {d0:+.4f} [{lo0:+.4f}, {hi0:+.4f}] | {sub(cells[1])} | {sub(cells[2])} |")

    pairs_ = [("+ scene and familiarity", "+ recalibration"),
              ("+ shot calling, best caller counts (soft max)", "+ per-player extra term (mean, control)"),
              ("+ extra term and shot calling (both)", "+ per-player extra term (mean, control)"),
              ("+ both, caller matters more on unfamiliar teams", "+ extra term and shot calling (both)"),
              ("+ extra term, first speed warrior gets more credit/blame", "+ per-player extra term (mean, control)")]
    lines += ["", "## Head to head on the test games", "", "| Model | vs | Δ [95% CI] |", "|---|---|---|"]
    for a_, b_ in pairs_:
        d, lo, hi = block_bootstrap_diff(ll(results[a_][0][test], y[test]), ll(results[b_][0][test], y[test]), sessions[test])
        lines.append(f"| {a_} | {b_} | {d:+.4f} [{lo:+.4f}, {hi:+.4f}] |")
    np.savez("results/team_effects_preds.npz", game_id=df.id.to_numpy(), y=y, test=test,
             **{k: v[0] for k, v in results.items()})

    full = best_runs["+ scene and familiarity"]
    lines += ["", "## Feature weights (scene and familiarity model, end of stream)", "",
              "Positive weight helps the team with more of the feature.", "",
              "| Term | Weight |", "|---|---|",
              f"| Weng-Lin logit scale | {full[3][0]:.3f} |", f"| Blue side bias | {full[3][1]:+.3f} |"]
    lines += [f"| {f} | {wv:+.3f} |" for f, wv in zip(FEATURES, full[3][2:])]
    for side in ("blue",):
        for f in FEATURES + ["scenes"]:
            col = df[f"{side}_{f}"]
            lines.append(f"| ({f}: blue-team mean {col.mean():.2f}, sd {col.std():.2f}) | |")

    # descriptive: one logistic regression over all games, Weng-Lin logit as an offset
    import statsmodels.api as sm
    Xd = pd.DataFrame({f: df[f"blue_{f}"] - df[f"gold_{f}"] for f in FEATURES})
    Xd["multi_scene"] = (df.blue_scenes > 1).astype(float) - (df.gold_scenes > 1).astype(float)
    Xd = sm.add_constant(Xd)
    for label_, mask in (("all games", np.ones(len(df), bool)), ("tournament games", src == "tournament"),
                         ("logged-in games", src == "hm")):
        fit = sm.GLM(y[mask], Xd[mask], family=sm.families.Binomial(), offset=df.base.to_numpy()[mask]).fit()
        ci = fit.conf_int()
        lines += ["", f"## Feature effects beyond Weng-Lin, one regression over {label_} (n={mask.sum()})", "",
                  "Logit units per unit of blue-minus-gold difference, 95% CI. 0.1 is about 2.5 points of win "
                  "probability in an even game. Descriptive (fit on all of these games at once).", "",
                  "| Term | Effect | 95% CI | p |", "|---|---|---|---|"]
        lines += [f"| {k} | {fit.params[k]:+.3f} | [{ci.loc[k, 0]:+.3f}, {ci.loc[k, 1]:+.3f}] | {fit.pvalues[k]:.3f} |"
                  for k in fit.params.index]

    both = best_runs["+ extra term and shot calling (both)"]
    names = {}
    for r in json.load(open("results/games.json")):
        for s in ("blue", "gold"):
            for x in r[s]:
                if x["id"]:
                    names[x["id"]] = x["name"]
    games_n = Counter(u for ids in df.blue.tolist() + df.gold.tolist() for u in ids)
    extra, caller = both[4]
    cal = pd.DataFrame([{"id": u, "name": names.get(u, f"#{u}"), "c": caller.get(u, 0.0), "extra": extra.get(u, 0.0),
                         "games": games_n[u]} for u in set(extra) | set(caller)])
    cal = cal.sort_values("c", ascending=False)
    cal.to_csv("results/shot_calling.csv", index=False)
    top = cal[cal.games >= 100]
    lines += ["", f"## Shot calling latent (both model, tau={both[1]['taus'][1]})", "",
              "From the model with both terms, so c is what the team's best caller adds beyond each player's own "
              "extra term. Players with 100+ rated games. In logit units: c = 0.1 for a team's best caller is "
              "about 2.5 percentage points of win probability in an even game.", "",
              "| Player | Shot calling c | Extra term | Games |", "|---|---|---|---|"]
    row = lambda r: f"| {r.name} | {r.c:+.3f} | {r.extra:+.3f} | {r.games} |"  # noqa: E731
    lines += [row(r) for r in top.head(15).itertuples()]
    lines += ["| … | | | |"] + [row(r) for r in top.tail(8).itertuples()]
    labels = pd.read_csv("data/comms_labels.csv")
    lines += ["", "## Check against hand labels (data/comms_labels.csv, not used in fitting)", "",
              "| Player | Label | Shot calling c | Percentile (100+ games) | Extra term | Games |", "|---|---|---|---|---|---|"]
    for lb in labels.itertuples():
        r = cal[cal.id == lb.user_id]
        if not len(r):
            lines.append(f"| {lb.name} | {lb.comms} | – | – | – | 0 |")
            continue
        r = r.iloc[0]
        pct = (top.c < r.c).mean()
        lines.append(f"| {lb.name} | {lb.comms} | {r.c:+.3f} | {pct:.0%} | {r.extra:+.3f} | {r.games} |")
    Path("results/team_effects.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
