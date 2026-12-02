# Inferred queens for the 2016–2020 teams

827 teams; 2 set by hand in data/legacy_queens.csv.

Slot weights (queen rate per listing slot, relative to first-listed, slots 5+ pooled): 1.00, 0.19, 0.30, 0.17, 0.20.

## Check without HiveMind evidence (5-fold)

241 teams have exactly one member who later queens mostly on HiveMind (5+ games); that member is taken as the queen. Old-sheet evidence only:

| Rule | Right |
|---|---|
| First-listed | 54% |
| Slot weights alone | 54% |
| Slot weights + the player's other old teams (EM) | 67% (log loss 1.47) |

## Confidence of the final assignment

| P(queen) | Teams |
|---|---|
| 0.9–1.0 | 286 |
| 0.8–0.9 | 154 |
| 0.6–0.8 | 212 |
| 0.4–0.6 | 139 |
| 0.0–0.4 | 36 |

First-listed member chosen for 78% of teams.

