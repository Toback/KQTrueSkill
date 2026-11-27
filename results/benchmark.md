# Progressive log loss benchmark

Data: 2586 games with all 10 players logged in, 2021-11-11 to 2025-12-22.
Split by time: burn-in 20% (unscored), tune to 50% (776 games), test the rest (1293 games, 187 cabinet-day sessions).
Warm slice: test games where all 10 seats had at least 10 earlier games in that role (495 games).
Δ is test log loss minus `SideRate (global)`, with a 95% bootstrap CI over sessions.

| Rater | Configs | Tune LL | Test LL | Δ vs global side rate [95% CI] | Warm LL | Brier | Acc | ECE |
|---|---|---|---|---|---|---|---|---|
| SideRate (global) | 3 | 0.6975 | 0.6934 | +0.0000 [+0.0000, +0.0000] | 0.6934 | 0.2501 | 49.1% | 0.012 |
| SideRate (per map) | 3 | 0.6983 | 0.6927 | -0.0007 [-0.0021, +0.0007] | 0.6919 | 0.2498 | 51.0% | 0.011 |
| Elo, one rating per player | 75 | 0.6338 | 0.6197 | -0.0737 [-0.1041, -0.0443] | 0.6039 | 0.2156 | 64.0% | 0.040 |
| Elo, queen/drone split | 75 | 0.6341 | 0.6093 | -0.0841 [-0.1129, -0.0563] | 0.5870 | 0.2116 | 65.8% | 0.027 |
| Weng-Lin, one rating per player | 864 | 0.6287 | 0.6138 | -0.0796 [-0.1085, -0.0511] | 0.5910 | 0.2136 | 64.1% | 0.037 |
| Weng-Lin, queen/drone split | 864 | 0.6312 | 0.6087 | -0.0847 [-0.1140, -0.0567] | 0.5867 | 0.2114 | 65.4% | 0.023 |
| Rolling logistic, queen/drone split | 48 | 0.6522 | 0.6309 | -0.0625 [-0.0910, -0.0344] | 0.6106 | 0.2210 | 64.0% | 0.032 |

## Selected hyperparameters

- **SideRate (global)**: prior=50, per_map=False
- **SideRate (per map)**: prior=10, per_map=True, map_prior=200
- **Elo, one rating per player**: k_drone=0.05, k_queen=0.1, k_side=0.0
- **Elo, queen/drone split**: k_drone=0.035, k_queen=0.15, k_side=0.0
- **Weng-Lin, one rating per player**: sigma0=0.5, sigma0_queen=0.5, tau=0, tau_day=0.01, queen_weight=2, k_side=0.0
- **Weng-Lin, queen/drone split**: sigma0=0.5, sigma0_queen=0.25, tau=0, tau_day=0, queen_weight=4, k_side=0.0
- **Rolling logistic, queen/drone split**: C=0.03, queen_scale=3, halflife_days=365, refit_every=10
