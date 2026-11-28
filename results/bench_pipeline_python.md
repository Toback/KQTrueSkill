# Pipeline benchmark (python, before optimization; synthetic data)

141152 games / 822165 logins in the export; streams: hm 7311, hm+tourn 17906 games. 4 CPUs, 4 workers.

| Stage | Seconds |
|---|---|
| read game.csv | 0.33 |
| read usergame.csv | 0.20 |
| drop_stale | 2.60 |
| load_games (total) | 3.38 |
| load_tournament_games (total) | 6.59 |

| Rater | Stream | Configs run / full | µs per game per config | Projected full-grid CPU s |
|---|---|---|---|---|
| SideRate (global) | hm | 3 / 3 | 17.18 | 0.4 |
| SideRate (global) | hm+tourn | 3 / 3 | 11.66 | 0.6 |
| Elo, one rating per player | hm | 6 / 75 | 33.62 | 18.4 |
| Elo, one rating per player | hm+tourn | 6 / 75 | 21.54 | 28.9 |
| Elo, queen/drone split | hm | 6 / 75 | 30.73 | 16.9 |
| Elo, queen/drone split | hm+tourn | 6 / 75 | 26.68 | 35.8 |
| Weng-Lin, one rating per player | hm | 6 / 864 | 70.14 | 443.0 |
| Weng-Lin, one rating per player | hm+tourn | 6 / 864 | 58.41 | 903.7 |
| Weng-Lin, queen/drone split | hm | 6 / 864 | 72.17 | 455.9 |
| Weng-Lin, queen/drone split | hm+tourn | 6 / 864 | 64.92 | 1004.4 |
| Rolling logistic, queen/drone split | hm | 2 / 48 | 2601.80 | 913.0 |
| Rolling logistic, queen/drone split | hm+tourn | 2 / 48 | 5442.57 | 4677.8 |

Projected full progressive grid: 8499 CPU-seconds, 283.6s wall on 30 cores; end to end (loading + grid) ≈ 296.7s.
