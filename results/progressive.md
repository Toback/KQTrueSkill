# Rolling-origin validation by half-year

Each half-year from 2023-01 to 2027-01 is scored with hyperparameters chosen by log loss over the preceding 365 days of the same stream. Ratings are updated continuously; every prediction uses only earlier games.

Tournament lineup inference: 40763 of 45485 tournament games matched to a HiveMind tournament; 12636 with a complete lineup (queens: {'known queen': 1050, 'login': 26628, 'map vote': 5418, 'team vote': 356, 'queen history': 1318, 'elimination': 942, 'sheet crown': 647}; drones: {'exact roster': 28127, 'anonymous filler': 4789, 'subs by appearances': 3443}).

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
| hm+tourn | SideRate (global) | 0.6945 (n=2592) | +0.0000 [+0.0000, +0.0000] | 0.6927 (n=10926) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn | Elo, one rating per player | 0.6050 (n=2592) | -0.0895 [-0.1095, -0.0709] | 0.5903 (n=10926) | -0.1024 [-0.1148, -0.0895] |
| hm+tourn | Elo, queen/drone split | 0.6010 (n=2592) | -0.0935 [-0.1119, -0.0744] | 0.5912 (n=10926) | -0.1015 [-0.1132, -0.0888] |
| hm+tourn | Weng-Lin, one rating per player | 0.6003 (n=2592) | -0.0942 [-0.1139, -0.0758] | 0.5850 (n=10926) | -0.1077 [-0.1201, -0.0945] |
| hm+tourn | Weng-Lin, queen/drone split | 0.5971 (n=2592) | -0.0975 [-0.1156, -0.0796] | 0.5867 (n=10926) | -0.1060 [-0.1179, -0.0936] |
| hm+tourn | Rolling logistic, queen/drone split | 0.6053 (n=2592) | -0.0892 [-0.1077, -0.0712] | 0.5914 (n=10926) | -0.1013 [-0.1133, -0.0895] |
| hm+tourn, no legacy | SideRate (global) | 0.6945 (n=2592) | +0.0000 [+0.0000, +0.0000] | 0.6927 (n=10926) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn, no legacy | Elo, one rating per player | 0.6064 (n=2592) | -0.0881 [-0.1080, -0.0690] | 0.5957 (n=10926) | -0.0969 [-0.1088, -0.0851] |
| hm+tourn, no legacy | Elo, queen/drone split | 0.6031 (n=2592) | -0.0914 [-0.1105, -0.0723] | 0.5943 (n=10926) | -0.0984 [-0.1098, -0.0864] |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.6063 (n=2592) | -0.0882 [-0.1078, -0.0700] | 0.5909 (n=10926) | -0.1018 [-0.1137, -0.0894] |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.6032 (n=2592) | -0.0913 [-0.1108, -0.0728] | 0.5901 (n=10926) | -0.1026 [-0.1143, -0.0904] |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.6080 (n=2592) | -0.0865 [-0.1045, -0.0694] | 0.5936 (n=10926) | -0.0991 [-0.1111, -0.0873] |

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
| hm+tourn | Elo, one rating per player | 0.617 | 0.644 | 0.603 | 0.594 | 0.587 | 0.593 | 0.553 | 0.638 |
| hm+tourn | Elo, queen/drone split | 0.610 | 0.645 | 0.608 | 0.580 | 0.587 | 0.594 | 0.545 | 0.624 |
| hm+tourn | Rolling logistic, queen/drone split | 0.621 | 0.648 | 0.615 | 0.583 | 0.576 | 0.606 | 0.559 | 0.608 |
| hm+tourn | SideRate (global) | 0.696 | 0.694 | 0.693 | 0.695 | 0.692 | 0.693 | 0.697 | 0.697 |
| hm+tourn | Weng-Lin, one rating per player | 0.612 | 0.648 | 0.601 | 0.584 | 0.583 | 0.590 | 0.540 | 0.619 |
| hm+tourn | Weng-Lin, queen/drone split | 0.608 | 0.644 | 0.601 | 0.572 | 0.582 | 0.590 | 0.540 | 0.623 |
| hm+tourn, no legacy | Elo, one rating per player | 0.612 | 0.657 | 0.609 | 0.588 | 0.589 | 0.590 | 0.560 | 0.636 |
| hm+tourn, no legacy | Elo, queen/drone split | 0.615 | 0.653 | 0.614 | 0.571 | 0.588 | 0.594 | 0.545 | 0.630 |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.620 | 0.658 | 0.623 | 0.581 | 0.577 | 0.609 | 0.561 | 0.611 |
| hm+tourn, no legacy | SideRate (global) | 0.696 | 0.694 | 0.693 | 0.695 | 0.692 | 0.693 | 0.697 | 0.697 |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.614 | 0.669 | 0.600 | 0.582 | 0.593 | 0.597 | 0.552 | 0.624 |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.614 | 0.658 | 0.610 | 0.573 | 0.589 | 0.590 | 0.549 | 0.622 |
| hm | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |
| hm+tourn | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |
| hm+tourn, no legacy | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |

### Inferred tournament games: log loss

| Stream | Rater | 2023H1 | 2023H2 | 2024H1 | 2024H2 | 2025H1 | 2025H2 | 2026H1 | 2026H2 |
|---|---|---|---|---|---|---|---|---|---|
| hm+tourn | Elo, one rating per player | 0.587 | 0.619 | 0.576 | 0.592 | 0.582 | 0.601 | 0.562 | 0.601 |
| hm+tourn | Elo, queen/drone split | 0.588 | 0.629 | 0.582 | 0.594 | 0.576 | 0.597 | 0.564 | 0.602 |
| hm+tourn | Rolling logistic, queen/drone split | 0.594 | 0.634 | 0.577 | 0.597 | 0.577 | 0.594 | 0.566 | 0.599 |
| hm+tourn | SideRate (global) | 0.696 | 0.694 | 0.693 | 0.692 | 0.693 | 0.692 | 0.692 | 0.692 |
| hm+tourn | Weng-Lin, one rating per player | 0.576 | 0.616 | 0.576 | 0.587 | 0.572 | 0.590 | 0.563 | 0.600 |
| hm+tourn | Weng-Lin, queen/drone split | 0.585 | 0.619 | 0.575 | 0.590 | 0.574 | 0.594 | 0.564 | 0.595 |
| hm+tourn, no legacy | Elo, one rating per player | 0.599 | 0.626 | 0.584 | 0.597 | 0.587 | 0.602 | 0.566 | 0.606 |
| hm+tourn, no legacy | Elo, queen/drone split | 0.602 | 0.627 | 0.588 | 0.596 | 0.584 | 0.599 | 0.562 | 0.603 |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.627 | 0.636 | 0.575 | 0.597 | 0.580 | 0.596 | 0.566 | 0.596 |
| hm+tourn, no legacy | SideRate (global) | 0.696 | 0.694 | 0.693 | 0.692 | 0.693 | 0.692 | 0.692 | 0.692 |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.602 | 0.629 | 0.578 | 0.591 | 0.577 | 0.597 | 0.563 | 0.601 |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.603 | 0.626 | 0.580 | 0.593 | 0.577 | 0.593 | 0.562 | 0.599 |
| hm+tourn | *games* | 655 | 919 | 1384 | 1914 | 1761 | 1833 | 952 | 1508 |
| hm+tourn, no legacy | *games* | 655 | 919 | 1384 | 1914 | 1761 | 1833 | 952 | 1508 |

