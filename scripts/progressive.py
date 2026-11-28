"""Rolling-origin validation by half-year, scored separately on HM and inferred tournament games.

Every config of every rater runs once over the full time-ordered stream (ratings
carry state throughout). For each half-year test period, each rater's config is
chosen by log loss over all games in the preceding `--tune-days`, then scored on
the period. So every test number uses hyperparameters chosen from earlier data only.

Two streams are compared:
  hm         only games with all 10 players logged in
  hm+tourn   those plus tournament games whose lineups were inferred from rosters

    python scripts/progressive.py
    python scripts/progressive.py --quick --limit 1500    # smoke test
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import load_games  # noqa: E402
from kqtrueskill.grids import FULL  # noqa: E402
from kqtrueskill.harness import block_bootstrap_diff, log_loss, run_grid  # noqa: E402
from kqtrueskill.legacy import load_legacy_games  # noqa: E402
from kqtrueskill.tournament import load_tournament_games  # noqa: E402

FIRST_TEST = pd.Timestamp("2023-01-01", tz="UTC")
LAST_TEST = pd.Timestamp("2027-01-01", tz="UTC")  # 2026H2 runs through the latest API games


def periods():
    """Half-year [start, end) test periods."""
    starts = pd.date_range(FIRST_TEST, LAST_TEST, freq="6MS", tz="UTC")
    return list(zip(starts[:-1], starts[1:]))


def label(start: pd.Timestamp) -> str:
    return f"{start.year}H{1 if start.month < 7 else 2}"


def evaluate_stream(games, raters, tune_days: int):
    """Returns (rows of per-period results, stitched selected preds per rater)."""
    y = np.array([g.blue_won for g in games], float)
    t = pd.DatetimeIndex([g.start for g in games])
    src = np.array([g.source for g in games])
    rows, stitched = [], {}
    for rlabel, name, grid in raters:
        t0 = time.time()
        configs, preds = run_grid(name, grid, games)
        losses = np.stack([log_loss(p, y) for p in preds])
        chosen = np.full(len(games), np.nan)
        for start, end in periods():
            tune = (t >= start - pd.Timedelta(days=tune_days)) & (t < start)
            test = (t >= start) & (t < end)
            if not tune.any() or not test.any():
                continue
            best = int(np.argmin(losses[:, tune].mean(1)))
            chosen[test] = preds[best, test]
            for s in ("hm", "tournament"):
                m = test & (src == s)
                if m.any():
                    rows.append({"rater": rlabel, "period": label(start), "source": s, "n": int(m.sum()),
                                 "ll": float(losses[best, m].mean()), "params": configs[best]})
        stitched[rlabel] = chosen
        print(f"    {rlabel}: {len(configs)} configs in {time.time() - t0:.0f}s", flush=True)
    return rows, stitched


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int)
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--tune-days", type=int, default=365)
    ap.add_argument("--out", type=Path, default=Path("results/progressive"))
    ap.add_argument("--legacy", action="store_true",
                    help="add a stream that also warms ratings on the 2016-2020 tournaments (legacy.py)")
    args = ap.parse_args()

    raters = [(l, n, {k: v[:1] for k, v in g.items()}) if args.quick else (l, n, g) for l, n, g in FULL]
    raters = [r for r in raters if r[0] != "SideRate (per map)"]
    hm = load_games()
    tourn, stats = load_tournament_games()
    hm_ids = {g.id for g in hm}
    combined = sorted(hm + [g for g in tourn if g.id not in hm_ids], key=lambda g: (g.start, g.id))
    streams = {"hm": hm, "hm+tourn": combined}
    if args.legacy:
        legacy, lstats = load_legacy_games()
        print(f"legacy: {lstats}")
        streams["hm+tourn+legacy"] = sorted(combined + legacy, key=lambda g: (g.start, g.id))
    if args.limit:
        cutoff = combined[: args.limit][-1].start
        streams = {k: [g for g in v if g.start <= cutoff] for k, v in streams.items()}
    print(f"tournament inference: {stats}")

    all_rows, stitched_all = [], {}
    for sname, games in streams.items():
        n_src = pd.Series([g.source for g in games]).value_counts().to_dict()
        print(f"  stream {sname}: {len(games)} games {n_src}", flush=True)
        rows, stitched = evaluate_stream(games, raters, args.tune_days)
        for r in rows:
            r["stream"] = sname
        all_rows += rows
        stitched_all[sname] = (games, stitched)

    df = pd.DataFrame(all_rows)
    lines = [
        "# Rolling-origin validation by half-year", "",
        f"Each half-year from {FIRST_TEST:%Y-%m} to {LAST_TEST:%Y-%m} is scored with hyperparameters chosen by "
        f"log loss over the preceding {args.tune_days} days of the same stream. Ratings are updated "
        "continuously; every prediction uses only earlier games.", "",
        f"Tournament lineup inference: {stats.matched} of {stats.tournament_games} tournament games matched "
        f"to a HiveMind tournament; {stats.kept} with a complete lineup "
        f"(queens: {dict(stats.queen_source)}; drones: {dict(stats.drone_source)}).", "",
    ]
    # pooled over all test periods
    lines += ["## All test periods pooled", "",
              "Δ is versus the global side-rate baseline on the same games, with a 95% bootstrap CI over "
              "cabinet-day sessions.", "",
              "| Stream | Rater | HM games LL | Δ HM [95% CI] | Tournament games LL | Δ tourn [95% CI] |",
              "|---|---|---|---|---|---|"]
    summary = []
    for sname, (games, stitched) in stitched_all.items():
        y = np.array([g.blue_won for g in games], float)
        src = np.array([g.source for g in games])
        blocks = np.array([g.session for g in games])
        ref = stitched["SideRate (global)"]
        scored = ~np.isnan(ref)
        for rlabel, p in stitched.items():
            cells = []
            for s in ("hm", "tournament"):
                m = scored & (src == s)
                if not m.any():
                    cells += ["–", "–"]
                    continue
                loss, rloss = log_loss(p[m], y[m]), log_loss(ref[m], y[m])
                d, lo, hi = block_bootstrap_diff(loss, rloss, blocks[m])
                cells += [f"{loss.mean():.4f} (n={m.sum()})", f"{d:+.4f} [{lo:+.4f}, {hi:+.4f}]"]
                summary.append({"stream": sname, "rater": rlabel, "source": s, "n": int(m.sum()),
                                "ll": float(loss.mean()), "delta": d, "lo": lo, "hi": hi})
            lines.append(f"| {sname} | {rlabel} | " + " | ".join(cells) + " |")

    lines += ["", "## By period", ""]
    for s in ("hm", "tournament"):
        sub = df[df.source == s]
        if sub.empty:
            continue
        piv = sub.pivot_table(index=["stream", "rater"], columns="period", values="ll")
        n = sub.drop_duplicates(["stream", "period"]).pivot_table(index="stream", columns="period", values="n")
        lines += [f"### {'HM (10-login)' if s == 'hm' else 'Inferred tournament'} games: log loss", "",
                  "| Stream | Rater | " + " | ".join(piv.columns) + " |",
                  "|---|---|" + "---|" * len(piv.columns)]
        for (sname, rlabel), r in piv.iterrows():
            lines.append(f"| {sname} | {rlabel} | " + " | ".join(f"{v:.3f}" for v in r.values) + " |")
        for sname, r in n.iterrows():
            lines.append(f"| {sname} | *games* | " + " | ".join(f"{int(v)}" if v == v else "–" for v in r.values) + " |")
        lines.append("")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    Path(f"{args.out}.md").write_text("\n".join(lines) + "\n")
    df.to_json(f"{args.out}_periods.json", orient="records", indent=1, default_handler=str)
    Path(f"{args.out}.json").write_text(json.dumps(summary, indent=1))
    for sname, (games, stitched) in stitched_all.items():
        np.savez(f"{args.out}_{sname.replace('+', '_')}_preds.npz", game_id=[g.id for g in games],
                 source=[g.source for g in games], y=[g.blue_won for g in games], **stitched)
    print("\n".join(lines))


if __name__ == "__main__":
    main()
