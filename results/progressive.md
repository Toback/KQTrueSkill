# Rolling-origin validation by half-year

Each half-year from 2023-01 to 2027-01 is scored with hyperparameters chosen by log loss over the preceding 365 days of the same stream. Ratings are updated continuously; every prediction uses only earlier games.

Tournament lineup inference: 40763 of 45485 tournament games matched to a HiveMind tournament; 12897 with a complete lineup (queens: {'known queen': 1050, 'login': 27156, 'map vote': 5497, 'team vote': 367, 'queen history': 1181, 'elimination': 1135, 'sheet crown': 630}; drones: {'exact roster': 27007, 'anonymous filler': 6677, 'subs by appearances': 3332}).

## All test periods pooled

Δ is versus the global side-rate baseline on the same games, with a 95% bootstrap CI over cabinet-day sessions.

| Stream | Rater | HM games LL | Δ HM [95% CI] | Tournament games LL | Δ tourn [95% CI] |
|---|---|---|---|---|---|
| hm | SideRate (global) | 0.6946 (n=2592) | +0.0000 [+0.0000, +0.0000] | – | – |
| hm | Elo, one rating per player | 0.6313 (n=2592) | -0.0633 [-0.0805, -0.0461] | – | – |
| hm | Elo, queen/drone split | 0.6275 (n=2592) | -0.0671 [-0.0837, -0.0506] | – | – |
| hm | Weng-Lin, one rating per player | 0.6274 (n=2592) | -0.0672 [-0.0858, -0.0490] | – | – |
| hm | Weng-Lin, queen/drone split | 0.6246 (n=2592) | -0.0700 [-0.0868, -0.0539] | – | – |
| hm | Rolling logistic, queen/drone split | 0.6395 (n=2592) | -0.0551 [-0.0709, -0.0388] | – | – |
| hm+tourn | SideRate (global) | 0.6945 (n=2592) | +0.0000 [+0.0000, +0.0000] | 0.6928 (n=11187) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn | Elo, one rating per player | 0.6045 (n=2592) | -0.0900 [-0.1096, -0.0707] | 0.5932 (n=11187) | -0.0996 [-0.1117, -0.0877] |
| hm+tourn | Elo, queen/drone split | 0.6011 (n=2592) | -0.0934 [-0.1124, -0.0742] | 0.5932 (n=11187) | -0.0995 [-0.1112, -0.0882] |
| hm+tourn | Weng-Lin, one rating per player | 0.6017 (n=2592) | -0.0928 [-0.1130, -0.0741] | 0.5877 (n=11187) | -0.1050 [-0.1176, -0.0930] |
| hm+tourn | Weng-Lin, queen/drone split | 0.5966 (n=2592) | -0.0978 [-0.1163, -0.0794] | 0.5901 (n=11187) | -0.1027 [-0.1145, -0.0914] |
| hm+tourn | Rolling logistic, queen/drone split | 0.6028 (n=2592) | -0.0916 [-0.1103, -0.0740] | 0.5956 (n=11187) | -0.0972 [-0.1091, -0.0854] |
| hm+tourn, no legacy | SideRate (global) | 0.6945 (n=2592) | +0.0000 [+0.0000, +0.0000] | 0.6928 (n=11187) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn, no legacy | Elo, one rating per player | 0.6069 (n=2592) | -0.0876 [-0.1075, -0.0681] | 0.5976 (n=11187) | -0.0952 [-0.1066, -0.0839] |
| hm+tourn, no legacy | Elo, queen/drone split | 0.6034 (n=2592) | -0.0910 [-0.1108, -0.0713] | 0.5957 (n=11187) | -0.0971 [-0.1085, -0.0860] |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.6046 (n=2592) | -0.0899 [-0.1096, -0.0715] | 0.5923 (n=11187) | -0.1004 [-0.1124, -0.0889] |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.6025 (n=2592) | -0.0919 [-0.1110, -0.0736] | 0.5917 (n=11187) | -0.1010 [-0.1124, -0.0899] |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.6056 (n=2592) | -0.0888 [-0.1073, -0.0717] | 0.5984 (n=11187) | -0.0943 [-0.1061, -0.0829] |

## By period

### HM (10-login) games: log loss

| Stream | Rater | 2023H1 | 2023H2 | 2024H1 | 2024H2 | 2025H1 | 2025H2 | 2026H1 | 2026H2 |
|---|---|---|---|---|---|---|---|---|---|
| hm | Elo, one rating per player | 0.637 | 0.659 | 0.614 | 0.614 | 0.642 | 0.633 | 0.584 | 0.674 |
| hm | Elo, queen/drone split | 0.637 | 0.659 | 0.615 | 0.589 | 0.637 | 0.624 | 0.598 | 0.679 |
| hm | Rolling logistic, queen/drone split | 0.647 | 0.672 | 0.644 | 0.614 | 0.630 | 0.648 | 0.597 | 0.658 |
| hm | SideRate (global) | 0.699 | 0.695 | 0.693 | 0.692 | 0.695 | 0.694 | 0.692 | 0.691 |
| hm | Weng-Lin, one rating per player | 0.630 | 0.661 | 0.615 | 0.604 | 0.631 | 0.630 | 0.576 | 0.686 |
| hm | Weng-Lin, queen/drone split | 0.633 | 0.659 | 0.616 | 0.588 | 0.632 | 0.620 | 0.591 | 0.668 |
| hm+tourn | Elo, one rating per player | 0.616 | 0.643 | 0.602 | 0.588 | 0.585 | 0.603 | 0.558 | 0.630 |
| hm+tourn | Elo, queen/drone split | 0.609 | 0.643 | 0.608 | 0.577 | 0.586 | 0.601 | 0.549 | 0.626 |
| hm+tourn | Rolling logistic, queen/drone split | 0.619 | 0.651 | 0.610 | 0.573 | 0.571 | 0.608 | 0.558 | 0.614 |
| hm+tourn | SideRate (global) | 0.696 | 0.694 | 0.694 | 0.695 | 0.692 | 0.693 | 0.696 | 0.696 |
| hm+tourn | Weng-Lin, one rating per player | 0.620 | 0.649 | 0.601 | 0.577 | 0.586 | 0.593 | 0.544 | 0.616 |
| hm+tourn | Weng-Lin, queen/drone split | 0.607 | 0.641 | 0.608 | 0.565 | 0.582 | 0.593 | 0.545 | 0.614 |
| hm+tourn, no legacy | Elo, one rating per player | 0.612 | 0.657 | 0.610 | 0.583 | 0.587 | 0.602 | 0.564 | 0.633 |
| hm+tourn, no legacy | Elo, queen/drone split | 0.615 | 0.652 | 0.616 | 0.567 | 0.586 | 0.602 | 0.549 | 0.626 |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.620 | 0.661 | 0.618 | 0.568 | 0.573 | 0.614 | 0.558 | 0.613 |
| hm+tourn, no legacy | SideRate (global) | 0.696 | 0.694 | 0.694 | 0.695 | 0.692 | 0.693 | 0.696 | 0.696 |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.614 | 0.669 | 0.601 | 0.575 | 0.589 | 0.600 | 0.551 | 0.610 |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.614 | 0.658 | 0.613 | 0.570 | 0.587 | 0.594 | 0.551 | 0.606 |
| hm | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |
| hm+tourn | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |
| hm+tourn, no legacy | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |

### Inferred tournament games: log loss

| Stream | Rater | 2023H1 | 2023H2 | 2024H1 | 2024H2 | 2025H1 | 2025H2 | 2026H1 | 2026H2 |
|---|---|---|---|---|---|---|---|---|---|
| hm+tourn | Elo, one rating per player | 0.587 | 0.618 | 0.576 | 0.594 | 0.585 | 0.600 | 0.572 | 0.611 |
| hm+tourn | Elo, queen/drone split | 0.589 | 0.627 | 0.581 | 0.597 | 0.580 | 0.598 | 0.572 | 0.604 |
| hm+tourn | Rolling logistic, queen/drone split | 0.594 | 0.631 | 0.579 | 0.603 | 0.585 | 0.599 | 0.583 | 0.597 |
| hm+tourn | SideRate (global) | 0.696 | 0.693 | 0.693 | 0.692 | 0.693 | 0.692 | 0.692 | 0.692 |
| hm+tourn | Weng-Lin, one rating per player | 0.580 | 0.614 | 0.576 | 0.588 | 0.578 | 0.589 | 0.578 | 0.602 |
| hm+tourn | Weng-Lin, queen/drone split | 0.585 | 0.618 | 0.576 | 0.592 | 0.579 | 0.596 | 0.577 | 0.600 |
| hm+tourn, no legacy | Elo, one rating per player | 0.599 | 0.621 | 0.582 | 0.599 | 0.592 | 0.601 | 0.574 | 0.612 |
| hm+tourn, no legacy | Elo, queen/drone split | 0.602 | 0.622 | 0.587 | 0.599 | 0.588 | 0.599 | 0.567 | 0.605 |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.627 | 0.633 | 0.577 | 0.606 | 0.590 | 0.600 | 0.579 | 0.596 |
| hm+tourn, no legacy | SideRate (global) | 0.696 | 0.693 | 0.693 | 0.692 | 0.693 | 0.692 | 0.692 | 0.692 |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.602 | 0.628 | 0.577 | 0.592 | 0.583 | 0.594 | 0.570 | 0.604 |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.603 | 0.623 | 0.580 | 0.595 | 0.581 | 0.592 | 0.570 | 0.602 |
| hm+tourn | *games* | 655 | 919 | 1458 | 2016 | 1850 | 1823 | 936 | 1530 |
| hm+tourn, no legacy | *games* | 655 | 919 | 1458 | 2016 | 1850 | 1823 | 936 | 1530 |

