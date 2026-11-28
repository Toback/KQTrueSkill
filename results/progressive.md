# Rolling-origin validation by half-year

Each half-year from 2023-01 to 2027-01 is scored with hyperparameters chosen by log loss over the preceding 365 days of the same stream. Ratings are updated continuously; every prediction uses only earlier games.

Tournament lineup inference: 40763 of 45485 tournament games matched to a HiveMind tournament; 12747 with a complete lineup (queens: {'known queen': 1008, 'login': 27181, 'map vote': 5422, 'team vote': 386, 'queen history': 1082, 'elimination': 1148, 'sheet crown': 593}; drones: {'exact roster': 26809, 'anonymous filler': 6631, 'subs by appearances': 3380}).

## All test periods pooled

Δ is versus the global side-rate baseline on the same games, with a 95% bootstrap CI over cabinet-day sessions.

| Stream | Rater | HM games LL | Δ HM [95% CI] | Tournament games LL | Δ tourn [95% CI] |
|---|---|---|---|---|---|
| hm | SideRate (global) | 0.6946 (n=2592) | +0.0000 [+0.0000, +0.0000] | – | – |
| hm | Elo, one rating per player | 0.6313 (n=2592) | -0.0633 [-0.0805, -0.0461] | – | – |
| hm | Elo, queen/drone split | 0.6275 (n=2592) | -0.0671 [-0.0837, -0.0506] | – | – |
| hm | Weng-Lin, one rating per player | 0.6274 (n=2592) | -0.0672 [-0.0858, -0.0490] | – | – |
| hm | Weng-Lin, queen/drone split | 0.6245 (n=2592) | -0.0702 [-0.0872, -0.0536] | – | – |
| hm | Rolling logistic, queen/drone split | 0.6395 (n=2592) | -0.0551 [-0.0709, -0.0388] | – | – |
| hm+tourn | SideRate (global) | 0.6945 (n=2592) | +0.0000 [+0.0000, +0.0000] | 0.6928 (n=11036) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn | Elo, one rating per player | 0.6032 (n=2592) | -0.0913 [-0.1111, -0.0720] | 0.5938 (n=11036) | -0.0990 [-0.1111, -0.0866] |
| hm+tourn | Elo, queen/drone split | 0.6005 (n=2592) | -0.0940 [-0.1127, -0.0751] | 0.5935 (n=11036) | -0.0992 [-0.1108, -0.0878] |
| hm+tourn | Weng-Lin, one rating per player | 0.5997 (n=2592) | -0.0948 [-0.1144, -0.0761] | 0.5886 (n=11036) | -0.1042 [-0.1164, -0.0920] |
| hm+tourn | Weng-Lin, queen/drone split | 0.5966 (n=2592) | -0.0979 [-0.1167, -0.0796] | 0.5909 (n=11036) | -0.1018 [-0.1137, -0.0897] |
| hm+tourn | Rolling logistic, queen/drone split | 0.6033 (n=2592) | -0.0912 [-0.1097, -0.0736] | 0.5942 (n=11036) | -0.0985 [-0.1102, -0.0867] |
| hm+tourn, no legacy | SideRate (global) | 0.6945 (n=2592) | +0.0000 [+0.0000, +0.0000] | 0.6928 (n=11036) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn, no legacy | Elo, one rating per player | 0.6074 (n=2592) | -0.0871 [-0.1077, -0.0674] | 0.5985 (n=11036) | -0.0943 [-0.1060, -0.0826] |
| hm+tourn, no legacy | Elo, queen/drone split | 0.6038 (n=2592) | -0.0907 [-0.1099, -0.0712] | 0.5964 (n=11036) | -0.0963 [-0.1078, -0.0854] |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.6054 (n=2592) | -0.0890 [-0.1089, -0.0703] | 0.5928 (n=11036) | -0.0999 [-0.1117, -0.0878] |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.6028 (n=2592) | -0.0917 [-0.1114, -0.0725] | 0.5936 (n=11036) | -0.0992 [-0.1109, -0.0880] |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.6050 (n=2592) | -0.0895 [-0.1080, -0.0719] | 0.5960 (n=11036) | -0.0968 [-0.1086, -0.0848] |

## By period

### HM (10-login) games: log loss

| Stream | Rater | 2023H1 | 2023H2 | 2024H1 | 2024H2 | 2025H1 | 2025H2 | 2026H1 | 2026H2 |
|---|---|---|---|---|---|---|---|---|---|
| hm | Elo, one rating per player | 0.637 | 0.659 | 0.614 | 0.614 | 0.642 | 0.633 | 0.584 | 0.674 |
| hm | Elo, queen/drone split | 0.637 | 0.659 | 0.615 | 0.589 | 0.637 | 0.624 | 0.598 | 0.679 |
| hm | Rolling logistic, queen/drone split | 0.647 | 0.672 | 0.644 | 0.614 | 0.630 | 0.648 | 0.597 | 0.658 |
| hm | SideRate (global) | 0.699 | 0.695 | 0.693 | 0.692 | 0.695 | 0.694 | 0.692 | 0.691 |
| hm | Weng-Lin, one rating per player | 0.630 | 0.661 | 0.615 | 0.604 | 0.631 | 0.630 | 0.576 | 0.686 |
| hm | Weng-Lin, queen/drone split | 0.633 | 0.660 | 0.616 | 0.587 | 0.632 | 0.620 | 0.589 | 0.673 |
| hm+tourn | Elo, one rating per player | 0.610 | 0.643 | 0.602 | 0.588 | 0.585 | 0.604 | 0.558 | 0.627 |
| hm+tourn | Elo, queen/drone split | 0.609 | 0.643 | 0.608 | 0.572 | 0.587 | 0.601 | 0.549 | 0.626 |
| hm+tourn | Rolling logistic, queen/drone split | 0.621 | 0.649 | 0.615 | 0.574 | 0.573 | 0.606 | 0.557 | 0.604 |
| hm+tourn | SideRate (global) | 0.696 | 0.694 | 0.694 | 0.695 | 0.692 | 0.693 | 0.696 | 0.696 |
| hm+tourn | Weng-Lin, one rating per player | 0.609 | 0.649 | 0.602 | 0.577 | 0.587 | 0.593 | 0.544 | 0.613 |
| hm+tourn | Weng-Lin, queen/drone split | 0.607 | 0.644 | 0.603 | 0.566 | 0.584 | 0.591 | 0.545 | 0.615 |
| hm+tourn, no legacy | Elo, one rating per player | 0.612 | 0.656 | 0.610 | 0.588 | 0.588 | 0.603 | 0.564 | 0.629 |
| hm+tourn, no legacy | Elo, queen/drone split | 0.615 | 0.652 | 0.615 | 0.570 | 0.587 | 0.603 | 0.549 | 0.623 |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.620 | 0.656 | 0.628 | 0.569 | 0.571 | 0.611 | 0.550 | 0.608 |
| hm+tourn, no legacy | SideRate (global) | 0.696 | 0.694 | 0.694 | 0.695 | 0.692 | 0.693 | 0.696 | 0.696 |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.614 | 0.668 | 0.601 | 0.576 | 0.593 | 0.601 | 0.556 | 0.607 |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.614 | 0.657 | 0.612 | 0.569 | 0.590 | 0.596 | 0.546 | 0.611 |
| hm | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |
| hm+tourn | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |
| hm+tourn, no legacy | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |

### Inferred tournament games: log loss

| Stream | Rater | 2023H1 | 2023H2 | 2024H1 | 2024H2 | 2025H1 | 2025H2 | 2026H1 | 2026H2 |
|---|---|---|---|---|---|---|---|---|---|
| hm+tourn | Elo, one rating per player | 0.585 | 0.618 | 0.579 | 0.594 | 0.584 | 0.600 | 0.575 | 0.612 |
| hm+tourn | Elo, queen/drone split | 0.589 | 0.629 | 0.583 | 0.594 | 0.581 | 0.599 | 0.574 | 0.605 |
| hm+tourn | Rolling logistic, queen/drone split | 0.592 | 0.632 | 0.577 | 0.601 | 0.583 | 0.597 | 0.580 | 0.599 |
| hm+tourn | SideRate (global) | 0.696 | 0.694 | 0.693 | 0.692 | 0.693 | 0.692 | 0.692 | 0.692 |
| hm+tourn | Weng-Lin, one rating per player | 0.579 | 0.614 | 0.579 | 0.590 | 0.578 | 0.593 | 0.580 | 0.598 |
| hm+tourn | Weng-Lin, queen/drone split | 0.586 | 0.619 | 0.577 | 0.593 | 0.580 | 0.595 | 0.577 | 0.604 |
| hm+tourn, no legacy | Elo, one rating per player | 0.599 | 0.621 | 0.583 | 0.601 | 0.592 | 0.601 | 0.578 | 0.613 |
| hm+tourn, no legacy | Elo, queen/drone split | 0.602 | 0.622 | 0.586 | 0.600 | 0.588 | 0.600 | 0.570 | 0.606 |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.627 | 0.634 | 0.574 | 0.599 | 0.584 | 0.601 | 0.575 | 0.597 |
| hm+tourn, no legacy | SideRate (global) | 0.696 | 0.694 | 0.693 | 0.692 | 0.693 | 0.692 | 0.692 | 0.692 |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.603 | 0.628 | 0.576 | 0.593 | 0.581 | 0.596 | 0.575 | 0.604 |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.603 | 0.623 | 0.584 | 0.597 | 0.582 | 0.597 | 0.571 | 0.601 |
| hm+tourn | *games* | 655 | 917 | 1402 | 1983 | 1842 | 1790 | 919 | 1528 |
| hm+tourn, no legacy | *games* | 655 | 917 | 1402 | 1983 | 1842 | 1790 | 919 | 1528 |

