# Pipeline benchmark (rust engine + faster loading; synthetic data)

141152 games / 822165 logins in the export; streams: hm 7311, hm+tourn 17906 games. 4 CPUs, 4 workers.

| Stage | Seconds |
|---|---|
| read game.csv | 0.32 |
| read usergame.csv | 0.20 |
| drop_stale | 0.83 |
| load_games (total) | 1.64 |
| load_tournament_games (total) | 3.43 |
| load_games + load_tournament_games (warm disk cache) | 0.15 |

| Rater | Stream | Configs run / full | µs per game per config | Projected full-grid CPU s |
|---|---|---|---|---|
| SideRate (global) | hm | 3 / 3 | 4.90 | 0.1 |
| SideRate (global) | hm+tourn | 3 / 3 | 4.64 | 0.2 |
| Elo, one rating per player | hm | 75 / 75 | 0.29 | 0.2 |
| Elo, one rating per player | hm+tourn | 75 / 75 | 0.29 | 0.4 |
| Elo, queen/drone split | hm | 75 / 75 | 0.28 | 0.2 |
| Elo, queen/drone split | hm+tourn | 75 / 75 | 0.29 | 0.4 |
| Weng-Lin, one rating per player | hm | 864 / 864 | 0.11 | 0.7 |
| Weng-Lin, one rating per player | hm+tourn | 864 / 864 | 0.11 | 1.6 |
| Weng-Lin, queen/drone split | hm | 864 / 864 | 0.10 | 0.7 |
| Weng-Lin, queen/drone split | hm+tourn | 864 / 864 | 0.10 | 1.5 |
| Rolling logistic, queen/drone split | hm | 48 / 48 | 277.37 | 97.3 |
| Rolling logistic, queen/drone split | hm+tourn | 48 / 48 | 715.44 | 614.9 |

Projected full progressive grid: 718 CPU-seconds, 24.0s wall on 30 cores; end to end (loading + grid) ≈ 29.1s.
