"""Time the end-to-end rating pipeline stage by stage, on real or synthetic data.

Stages: reading the CSVs, stale-login detection, load_games, load_tournament_games,
then the progressive grid of every rater in grids.FULL on both streams (hm and
hm+tourn), as scripts/progressive.py runs it. The grid is sampled: `--sample` configs
per rater (spread over the grid) run on the full stream, and the time is projected
to the whole grid. `--sample 0` runs every config.

    # synthetic data at about real scale
    python scripts/make_synthetic_data.py --out /tmp/kqsynth
    KQ_DATA_DIR=/tmp/kqsynth/hivemind KQ_SHEETS_DIR=/tmp/kqsynth/sheets \\
        python scripts/bench_pipeline.py --engine python --out results/bench_python
    ... --engine rust --out results/bench_rust
    # check the two engines agree on sampled configs
    ... --check

On synthetic data the hand-curated files under data/ (account merges, known queens,
roster additions, aliases) name real teams and users, so `--no-curated` skips them.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill import data as kdata  # noqa: E402
from kqtrueskill import tournament as ktour  # noqa: E402
from kqtrueskill.grids import FULL  # noqa: E402
from kqtrueskill.harness import expand_grid, log_loss, run_grid  # noqa: E402
from kqtrueskill.stale import drop_stale  # noqa: E402


class Timer:
    def __init__(self):
        self.rows: list[dict] = []

    def __call__(self, stage: str, fn, *a, **kw):
        t0 = time.perf_counter()
        out = fn(*a, **kw)
        dt = time.perf_counter() - t0
        self.rows.append({"stage": stage, "seconds": dt})
        print(f"  {stage}: {dt:.2f}s", flush=True)
        return out


def sample_configs(grid: dict, k: int, seed: int = 0) -> list[dict]:
    configs = expand_grid(grid)
    if k <= 0 or k >= len(configs):
        return configs
    idx = np.random.default_rng(seed).choice(len(configs), k, replace=False)
    return [configs[i] for i in sorted(idx)]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", choices=["python", "rust"], default=os.environ.get("KQ_ENGINE", "rust"))
    ap.add_argument("--sample", type=int, help="configs per rater; 0 = full grid "
                    "(default: full grid for rust, 6 for python)")
    ap.add_argument("--sample-slow", type=int, default=2, help="configs for RollingLogistic under python")
    ap.add_argument("--workers", type=int, default=os.cpu_count())
    ap.add_argument("--project-workers", type=int, default=30, help="cores to project full-grid wall time for")
    ap.add_argument("--no-curated", action="store_true")
    ap.add_argument("--check", action="store_true", help="also run the other engine on sampled configs and compare")
    ap.add_argument("--skip", default="", help="comma-separated rater labels to skip")
    ap.add_argument("--out", type=Path, default=Path("results/bench_pipeline"))
    args = ap.parse_args()
    os.environ["KQ_ENGINE"] = args.engine
    if args.sample is None:
        args.sample = 0 if args.engine == "rust" else 6
    cache_setting = os.environ.get("KQ_CACHE")
    os.environ["KQ_CACHE"] = "0"  # time the real parsing and inference

    if args.no_curated:
        missing = Path("/nonexistent")
        kdata.ACCOUNT_MERGES = missing
        ktour.KNOWN_QUEENS = ktour.ROSTER_ADDITIONS = ktour.PLAYER_ALIASES = missing
        ktour._add_roster_members.__defaults__ = (missing, None)
        ktour._known_queens.__defaults__ = (missing,)

    timer = Timer()
    print(f"engine={args.engine} data={kdata.DEFAULT_DATA_DIR}", flush=True)
    g = timer("read game.csv", kdata.read_hivemind, "game.csv")
    ug = timer("read usergame.csv", kdata.read_hivemind, "usergame.csv",
               usecols=["game_id", "position_id", "user_id"])
    timer("drop_stale", drop_stale, ug.dropna(subset=["user_id"]), g)
    hm = timer("load_games (total)", kdata.load_games)
    tourn, stats = timer("load_tournament_games (total)", ktour.load_tournament_games)
    # what later scripts in the refresh pay once the disk cache is warm
    import tempfile
    from kqtrueskill import cache as kcache
    if cache_setting != "0":
        os.environ["KQ_CACHE"] = "1"
        kcache.CACHE_DIR = Path(tempfile.mkdtemp())
        kdata.load_games()
        ktour.load_tournament_games()
        timer("load_games + load_tournament_games (warm disk cache)",
              lambda: (kdata.load_games(), ktour.load_tournament_games()))
    hm_ids = {x.id for x in hm}
    combined = sorted(hm + [x for x in tourn if x.id not in hm_ids], key=lambda x: (x.start, x.id))
    streams = {"hm": hm, "hm+tourn": combined}
    print(f"  {len(g)} games in game.csv, {len(ug)} usergame rows; hm {len(hm)}, "
          f"tournament {len(tourn)}, combined {len(combined)}", flush=True)
    load_seconds = sum(r["seconds"] for r in timer.rows if "(total)" in r["stage"])  # uncached

    skip = {s.strip() for s in args.skip.split(",") if s.strip()}
    grid_rows = []
    for label, name, grid in FULL:
        if label in skip or label == "SideRate (per map)":  # progressive.py drops it
            continue
        n_full = len(expand_grid(grid))
        k = args.sample_slow if (name == "RollingLogistic" and args.engine == "python" and args.sample) else args.sample
        configs = sample_configs(grid, k)
        for sname, games in streams.items():
            os.environ["KQ_ENGINE"] = args.engine
    if args.sample is None:
        args.sample = 0 if args.engine == "rust" else 6
    cache_setting = os.environ.get("KQ_CACHE")
    os.environ["KQ_CACHE"] = "0"  # time the real parsing and inference
            t0 = time.perf_counter()
            _, preds = run_grid(name, configs, games, args.workers)
            wall = time.perf_counter() - t0
            # wall time per config-run on `workers` cores, scaled to full grid
            per_cfg_cpu = wall * min(args.workers, len(configs)) / len(configs)
            y = np.array([x.blue_won for x in games], float)
            row = {"rater": label, "stream": sname, "games": len(games), "configs_run": len(configs),
                   "configs_full": n_full, "wall_s": wall, "cpu_s_per_config": per_cfg_cpu,
                   "us_per_game": per_cfg_cpu / len(games) * 1e6,
                   "projected_full_cpu_s": per_cfg_cpu * n_full,
                   "projected_full_wall_s": per_cfg_cpu * n_full / min(args.project_workers, n_full),
                   "mean_ll_first_config": float(log_loss(preds[0], y).mean())}
            if args.check:
                os.environ["KQ_ENGINE"] = "python" if args.engine == "rust" else "rust"
                _, other = run_grid(name, configs, games, args.workers)
                row["max_abs_diff_vs_other_engine"] = float(np.abs(preds - other).max())
                row["max_ll_diff_vs_other_engine"] = float(max(
                    abs(log_loss(a, y).mean() - log_loss(b, y).mean()) for a, b in zip(preds, other)))
            grid_rows.append(row)
            extra = (f", max |Δp| vs other engine {row['max_abs_diff_vs_other_engine']:.2e}"
                     if args.check else "")
            print(f"  {label} [{sname}]: {len(configs)}/{n_full} configs in {wall:.1f}s "
                  f"({row['us_per_game']:.1f} us/game/config, projected full grid "
                  f"{row['projected_full_cpu_s']:.0f} cpu-s){extra}", flush=True)

    grid_cpu = sum(r["projected_full_cpu_s"] for r in grid_rows)
    grid_wall = sum(r["projected_full_wall_s"] for r in grid_rows)
    summary = {
        "engine": args.engine, "host": platform.node(), "cpus": os.cpu_count(), "workers": args.workers,
        "data_dir": str(kdata.DEFAULT_DATA_DIR), "games_csv": len(g), "usergame_rows": len(ug),
        "hm_games": len(hm), "tournament_games": len(tourn), "combined_games": len(combined),
        "stages": timer.rows, "load_seconds": load_seconds, "grid": grid_rows,
        "projected_grid_cpu_s": grid_cpu, "projected_grid_wall_s_at": {args.project_workers: grid_wall},
        "projected_end_to_end_wall_s": load_seconds + grid_wall,
    }
    lines = [f"# Pipeline benchmark ({args.engine})", "",
             f"{len(g)} games / {len(ug)} logins in the export; streams: hm {len(hm)}, "
             f"hm+tourn {len(combined)} games. {os.cpu_count()} CPUs, {args.workers} workers.", "",
             "| Stage | Seconds |", "|---|---|"]
    lines += [f"| {r['stage']} | {r['seconds']:.2f} |" for r in timer.rows]
    lines += ["", "| Rater | Stream | Configs run / full | µs per game per config | Projected full-grid CPU s |"
              + (" max abs Δp vs other engine |" if args.check else ""),
              "|---|---|---|---|---|" + ("---|" if args.check else "")]
    for r in grid_rows:
        lines.append(f"| {r['rater']} | {r['stream']} | {r['configs_run']} / {r['configs_full']} | "
                     f"{r['us_per_game']:.2f} | {r['projected_full_cpu_s']:.1f} |"
                     + (f" {r['max_abs_diff_vs_other_engine']:.1e} |" if args.check else ""))
    lines += ["", f"Projected full progressive grid: {grid_cpu:.0f} CPU-seconds, "
              f"{grid_wall:.1f}s wall on {args.project_workers} cores; "
              f"end to end (loading + grid) ≈ {load_seconds + grid_wall:.1f}s."]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    Path(f"{args.out}.md").write_text("\n".join(lines) + "\n")
    Path(f"{args.out}.json").write_text(json.dumps(summary, indent=1, default=str))
    print("\n".join(lines))


if __name__ == "__main__":
    main()
