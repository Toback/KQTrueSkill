# Inferred queens for the 2016–2020 teams

827 teams; 2 set by hand in data/legacy_queens.csv.

Slot weights (queen rate per listing slot, relative to first-listed, slots 5+ pooled): 1.00, 0.19, 0.29, 0.16, 0.21.

## Check without HiveMind evidence (5-fold)

238 teams have exactly one member who later queens mostly on HiveMind (5+ games); that member is taken as the queen. Old-sheet evidence only:

| Rule | Right |
|---|---|
| First-listed | 55% |
| Slot weights alone | 55% |
| Slot weights + the player's other old teams (EM) | 70% (log loss 0.96) |

## Confidence of the final assignment

| P(queen) | Teams |
|---|---|
| 0.9–1.0 | 282 |
| 0.8–0.9 | 167 |
| 0.6–0.8 | 199 |
| 0.4–0.6 | 144 |
| 0.0–0.4 | 35 |

First-listed member chosen for 77% of teams.

