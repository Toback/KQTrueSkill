# KQTrueSkill

Pregame rating systems for Killer Queen (arcade), compared by progressive log loss:
each game is predicted from earlier games only, scored, then used to update.

A fresh start; the 2021 fork it replaces is kept for reference at
`~/projects/external/KQTrueSkill`.

## Data

`kqtrueskill/data.py` loads games from `~/projects/KQ_hivemind_data/unfiltered_partitioned`
(`game.csv` + `usergame.csv`) where all 10 seats have a distinct logged-in user:
2,586 games, Nov 2021 – Dec 2025, 547 players, ~75% tournament games.
Positions: 1 = gold queen, 2 = blue queen, odd = gold, even = blue.

## Evaluation

`kqtrueskill/harness.py`. Chronological split: first 20% warms ratings (unscored),
20–50% tunes hyperparameters by grid search, 50–100% is the reported test window.
Confidence intervals come from a paired bootstrap over cabinet-day sessions,
since games within a night (and a tournament set) are correlated.
The "warm" slice is test games where every seat has ≥10 earlier games in its role.

```bash
~/envs/pytorch/bin/python scripts/benchmark.py            # ~15s on 30 cores
~/envs/pytorch/bin/python scripts/benchmark.py --quick --limit 400   # smoke test
~/envs/pytorch/bin/python -m pytest -q tests
```

Results go to `results/benchmark.{md,json}` and per-game predictions to
`results/benchmark_preds.npz`.

## Raters (`kqtrueskill/raters.py`)

All key skill by `(user_id, role)`; `split_roles=False` gives one rating per player.

- `SideRate`: baseline running blue win rate, optionally per map.
- `Elo`: online logistic regression on summed ratings, separate `k_queen` / `k_drone`.
- `WengLin`: OpenSkill's Bradley-Terry update (implemented here), with a queen weight in
  the team sum, per-game `tau`, and per-day inactivity variance growth `tau_day`.
- `RollingLogistic`: L2 logistic regression on ±1 seat indicators, refit every 10 games,
  recency-weighted.

Each has an optional per-map side term learned online (`k_side`); tuning turned it off.

## First results (2026-11-26)

Test window: 1,293 games, 187 sessions. Log loss in nats; lower is better.

| Rater | Test LL | Warm LL |
|---|---|---|
| Blue win rate baseline | 0.6934 | 0.6934 |
| Elo, one rating per player | 0.6197 | 0.6039 |
| Elo, queen/drone split | 0.6093 | 0.5870 |
| Weng-Lin, one rating per player | 0.6138 | 0.5910 |
| Weng-Lin, queen/drone split | 0.6087 | 0.5867 |
| Rolling logistic, split | 0.6309 | 0.6106 |

- The queen/drone split helps: −0.011 [−0.021, −0.001] for Elo, −0.005 [−0.013, +0.004]
  for Weng-Lin (paired, 95% CI).
- Queens dominate team strength. Tuned Elo moves queen ratings ~4× faster than drone
  ratings (k 0.15 vs 0.035), and tuned Weng-Lin weights the queen 4× in the team sum.
- Elo and Weng-Lin (split) are tied: −0.0001 [−0.0035, +0.0033].
- Side advantage is negligible (blue 50.5%); per-map side terms don't help.
- The rolling logistic model is clearly worse (+0.027 vs Weng-Lin), probably because a
  single L2 penalty over 4 years of data can't track changing skill as well as online updates.

## Inferred tournament games (2026-11-26)

`kqtrueskill/tournament.py` infers lineups for HiveMind tournament games that weren't fully
logged in. It matches the game's team names to HiveMind tournament teams
(`~/projects/kq_tournament_sheets/hivemind/raw/{team,player}.json`) within a few days of the
tournament date. Then it fills each queen from that game's logins, the team's usual queen at
the event, a crown on the signup sheet (`kq_tournament_sheets/sheets`), or the roster
member with by far the most queen games. Drones come from the remaining roster.
Of 36,821 tournament games, 33,088 match one tournament and 9,769 get a full lineup.
On logged-in tournament games with their logins hidden, 98.4% of inferred queens and
92.5% of inferred drones are right (`scripts/validate_inference.py`).

`scripts/progressive.py` scores each half-year of 2023–2025 with settings picked from
the 12 months before it, separately for logged-in (HM) and inferred tournament games:

| Trained on | System | HM games LL | Tournament games LL |
|---|---|---|---|
| HM only | Weng-Lin, queen/drone | 0.6218 | – |
| HM + tournament | Side-rate baseline | 0.6972 | 0.6934 |
| HM + tournament | Elo, queen/drone | 0.6034 | 0.5996 |
| HM + tournament | Weng-Lin, one rating | 0.6058 | 0.5931 |
| HM + tournament | Weng-Lin, queen/drone | 0.6009 | 0.5953 |

- Adding inferred tournament games improves HM-game log loss by 0.021 [0.012, 0.030]
  (Weng-Lin, paired over sessions).
- The queen/drone split helps on HM games (−0.005 [−0.011, +0.002]) but not on tournament
  games (+0.002 [−0.001, +0.005]). Tournament teams play fixed lineups all weekend,
  so a single rating per player may already capture them.

`scripts/export_ratings.py` and `scripts/export_dashboard.py` write the leaderboard and
validation data used by the KQ Ratings Lab dashboard (`dashboard/index.html`).

## Performance

`scripts/bench_pipeline.py` times each stage (CSV reads, stale-login detection, `load_games`,
`load_tournament_games`, then every rater's progressive grid on both streams, as
`progressive.py` runs it). Without the real exports, `scripts/make_synthetic_data.py` writes
HiveMind-format data at about real scale (141k games, 822k logins, 18k-game hm+tourn stream):

```bash
python scripts/make_synthetic_data.py --out /tmp/kqsynth
export KQ_DATA_DIR=/tmp/kqsynth/hivemind KQ_SHEETS_DIR=/tmp/kqsynth/sheets
python scripts/bench_pipeline.py --engine rust --no-curated            # full grid
python scripts/bench_pipeline.py --engine python --no-curated          # sampled, projected
python scripts/bench_pipeline.py --engine rust --no-curated --check --sample 6  # engines agree?
```

The raters run in a Rust extension (`rust/`, module `kqrate`; `pip install ./rust`).
`harness.run_grid` uses it when installed; `KQ_ENGINE=python` forces the Python raters.
Elo, Weng-Lin and side rate repeat the Python arithmetic and agree to ~4e-16.
Rolling logistic solves the same problem as scikit-learn by warm-started Newton-CG, to a tighter
tolerance: it matches sklearn run at `tol=1e-10` to ~1e-6, while sklearn's default `tol=1e-4`
itself leaves P off by up to ~2e-2.

On the synthetic data, 4 cores (`results/bench_pipeline_{python,rust}.md`):

| Stage | Python | Now |
|---|---|---|
| `load_games` + `load_tournament_games` | 10.0 s | 5.1 s (0.15 s from the disk cache) |
| Elo grids (150 configs × 2 streams) | 100 CPU-s | 1.2 CPU-s |
| Weng-Lin grids (1,728 configs × 2 streams) | 2,810 CPU-s | 4.5 CPU-s |
| Rolling logistic grid (48 configs × 2 streams) | 5,590 CPU-s | 712 CPU-s |
| Whole progressive grid | 8,500 CPU-s | 718 CPU-s (3m13s wall on 4 cores) |

Rolling logistic is now nearly all of the remaining time; dropping it from `grids.FULL`
would make the progressive run take seconds.
Loaded streams are cached in `results/.cache/`, keyed by every input file's size and mtime and
the package source, so the dozen scripts in `refresh_all.sh` parse and infer once
(`KQ_CACHE=0` bypasses).

## Ideas not yet tried

- Margin of victory: win condition and duration (`game.csv`), or averaged in-game win
  probability from the KQuity LightGBM model, as a soft outcome.
- Per-player event stats (queen kills/deaths, berries, snail distance) as extra
  per-role observations.
- A shared per-user skill plus a role offset instead of fully independent role ratings.
- 9-login games with the anonymous seat as a high-variance per-cabinet prior, as KQuity's
  `compute_ratings.py` does.
- TrueSkill Through Time, refit on a rolling basis.
