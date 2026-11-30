# Rolling-origin validation by half-year

Each half-year from 2023-01 to 2027-01 is scored with hyperparameters chosen by log loss over the preceding 365 days of the same stream. Ratings are updated continuously; every prediction uses only earlier games. Log loss is in bits: a coin flip scores 1, lower is better.

Tournament lineup inference: 40763 of 45485 tournament games matched to a HiveMind tournament; 12636 with a complete lineup (queens: {'known queen': 1050, 'login': 26628, 'map vote': 5418, 'team vote': 356, 'queen history': 1318, 'elimination': 942, 'sheet crown': 647}; drones: {'exact roster': 28127, 'anonymous filler': 4789, 'subs by appearances': 3443}).

## All test periods pooled

Δ is versus the global side-rate baseline on the same games, with a 95% bootstrap CI over cabinet-day sessions.

| Stream | Rater | HM games LL | Δ HM [95% CI] | Tournament games LL | Δ tourn [95% CI] |
|---|---|---|---|---|---|
| hm | SideRate (global) | 1.0021 (n=2592) | +0.0000 [+0.0000, +0.0000] | – | – |
| hm | Elo, one rating per player | 0.9108 (n=2592) | -0.0914 [-0.1161, -0.0665] | – | – |
| hm | Elo, queen/drone split | 0.9053 (n=2592) | -0.0968 [-0.1208, -0.0730] | – | – |
| hm | Weng-Lin, one rating per player | 0.9051 (n=2592) | -0.0970 [-0.1238, -0.0707] | – | – |
| hm | Weng-Lin, queen/drone split | 0.9011 (n=2592) | -0.1010 [-0.1253, -0.0778] | – | – |
| hm | Rolling logistic, queen/drone split | 0.9226 (n=2592) | -0.0795 [-0.1023, -0.0559] | – | – |
| hm+tourn | SideRate (global) | 1.0020 (n=2592) | +0.0000 [+0.0000, +0.0000] | 0.9993 (n=10926) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn | Elo, one rating per player | 0.8729 (n=2592) | -0.1291 [-0.1580, -0.1023] | 0.8516 (n=10926) | -0.1477 [-0.1656, -0.1291] |
| hm+tourn | Elo, queen/drone split | 0.8671 (n=2592) | -0.1348 [-0.1615, -0.1074] | 0.8529 (n=10926) | -0.1465 [-0.1634, -0.1281] |
| hm+tourn | Weng-Lin, one rating per player | 0.8661 (n=2592) | -0.1359 [-0.1644, -0.1094] | 0.8440 (n=10926) | -0.1553 [-0.1733, -0.1364] |
| hm+tourn | Weng-Lin, queen/drone split | 0.8614 (n=2592) | -0.1406 [-0.1667, -0.1148] | 0.8464 (n=10926) | -0.1529 [-0.1701, -0.1350] |
| hm+tourn | Rolling logistic, queen/drone split | 0.8733 (n=2592) | -0.1287 [-0.1554, -0.1027] | 0.8532 (n=10926) | -0.1461 [-0.1634, -0.1291] |
| hm+tourn, no legacy | SideRate (global) | 1.0020 (n=2592) | +0.0000 [+0.0000, +0.0000] | 0.9993 (n=10926) | +0.0000 [+0.0000, +0.0000] |
| hm+tourn, no legacy | Elo, one rating per player | 0.8748 (n=2592) | -0.1272 [-0.1558, -0.0995] | 0.8595 (n=10926) | -0.1399 [-0.1569, -0.1227] |
| hm+tourn, no legacy | Elo, queen/drone split | 0.8701 (n=2592) | -0.1318 [-0.1594, -0.1043] | 0.8574 (n=10926) | -0.1419 [-0.1584, -0.1247] |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.8748 (n=2592) | -0.1272 [-0.1555, -0.1010] | 0.8525 (n=10926) | -0.1469 [-0.1640, -0.1290] |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.8702 (n=2592) | -0.1317 [-0.1598, -0.1050] | 0.8513 (n=10926) | -0.1480 [-0.1650, -0.1304] |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.8771 (n=2592) | -0.1249 [-0.1508, -0.1001] | 0.8563 (n=10926) | -0.1430 [-0.1603, -0.1260] |

## By period

### HM (10-login) games: log loss

| Stream | Rater | 2023H1 | 2023H2 | 2024H1 | 2024H2 | 2025H1 | 2025H2 | 2026H1 | 2026H2 |
|---|---|---|---|---|---|---|---|---|---|
| hm | Elo, one rating per player | 0.918 | 0.950 | 0.885 | 0.885 | 0.926 | 0.914 | 0.842 | 0.973 |
| hm | Elo, queen/drone split | 0.918 | 0.951 | 0.887 | 0.850 | 0.919 | 0.900 | 0.863 | 0.979 |
| hm | Rolling logistic, queen/drone split | 0.933 | 0.969 | 0.929 | 0.886 | 0.910 | 0.935 | 0.862 | 0.949 |
| hm | SideRate (global) | 1.009 | 1.003 | 1.000 | 0.998 | 1.003 | 1.001 | 0.998 | 0.997 |
| hm | Weng-Lin, one rating per player | 0.909 | 0.954 | 0.888 | 0.872 | 0.910 | 0.909 | 0.831 | 0.990 |
| hm | Weng-Lin, queen/drone split | 0.913 | 0.951 | 0.889 | 0.849 | 0.912 | 0.894 | 0.853 | 0.964 |
| hm+tourn | Elo, one rating per player | 0.890 | 0.929 | 0.870 | 0.856 | 0.847 | 0.856 | 0.798 | 0.920 |
| hm+tourn | Elo, queen/drone split | 0.880 | 0.930 | 0.877 | 0.837 | 0.846 | 0.857 | 0.786 | 0.901 |
| hm+tourn | Rolling logistic, queen/drone split | 0.896 | 0.935 | 0.887 | 0.841 | 0.831 | 0.875 | 0.807 | 0.877 |
| hm+tourn | SideRate (global) | 1.004 | 1.001 | 1.000 | 1.003 | 0.998 | 1.000 | 1.005 | 1.005 |
| hm+tourn | Weng-Lin, one rating per player | 0.883 | 0.936 | 0.867 | 0.843 | 0.842 | 0.852 | 0.780 | 0.894 |
| hm+tourn | Weng-Lin, queen/drone split | 0.878 | 0.929 | 0.868 | 0.825 | 0.840 | 0.851 | 0.779 | 0.898 |
| hm+tourn, no legacy | Elo, one rating per player | 0.883 | 0.948 | 0.879 | 0.848 | 0.849 | 0.851 | 0.808 | 0.918 |
| hm+tourn, no legacy | Elo, queen/drone split | 0.887 | 0.942 | 0.886 | 0.824 | 0.848 | 0.857 | 0.786 | 0.910 |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.894 | 0.949 | 0.899 | 0.839 | 0.832 | 0.878 | 0.809 | 0.881 |
| hm+tourn, no legacy | SideRate (global) | 1.004 | 1.001 | 1.000 | 1.003 | 0.998 | 1.000 | 1.005 | 1.005 |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.886 | 0.965 | 0.866 | 0.839 | 0.856 | 0.861 | 0.796 | 0.900 |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.885 | 0.950 | 0.880 | 0.827 | 0.850 | 0.851 | 0.791 | 0.898 |
| hm | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |
| hm+tourn | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |
| hm+tourn, no legacy | *games* | 505 | 391 | 356 | 399 | 353 | 253 | 208 | 127 |

### Inferred tournament games: log loss

| Stream | Rater | 2023H1 | 2023H2 | 2024H1 | 2024H2 | 2025H1 | 2025H2 | 2026H1 | 2026H2 |
|---|---|---|---|---|---|---|---|---|---|
| hm+tourn | Elo, one rating per player | 0.847 | 0.893 | 0.831 | 0.854 | 0.839 | 0.867 | 0.811 | 0.867 |
| hm+tourn | Elo, queen/drone split | 0.848 | 0.907 | 0.839 | 0.858 | 0.831 | 0.861 | 0.813 | 0.869 |
| hm+tourn | Rolling logistic, queen/drone split | 0.857 | 0.914 | 0.833 | 0.861 | 0.833 | 0.857 | 0.817 | 0.864 |
| hm+tourn | SideRate (global) | 1.005 | 1.001 | 1.000 | 0.998 | 1.000 | 0.998 | 0.998 | 0.998 |
| hm+tourn | Weng-Lin, one rating per player | 0.831 | 0.889 | 0.831 | 0.846 | 0.825 | 0.851 | 0.813 | 0.865 |
| hm+tourn | Weng-Lin, queen/drone split | 0.844 | 0.894 | 0.829 | 0.851 | 0.828 | 0.857 | 0.813 | 0.859 |
| hm+tourn, no legacy | Elo, one rating per player | 0.864 | 0.903 | 0.843 | 0.861 | 0.847 | 0.869 | 0.817 | 0.874 |
| hm+tourn, no legacy | Elo, queen/drone split | 0.868 | 0.904 | 0.848 | 0.860 | 0.843 | 0.864 | 0.810 | 0.870 |
| hm+tourn, no legacy | Rolling logistic, queen/drone split | 0.904 | 0.918 | 0.830 | 0.861 | 0.837 | 0.860 | 0.817 | 0.860 |
| hm+tourn, no legacy | SideRate (global) | 1.005 | 1.001 | 1.000 | 0.998 | 1.000 | 0.998 | 0.998 | 0.998 |
| hm+tourn, no legacy | Weng-Lin, one rating per player | 0.869 | 0.908 | 0.834 | 0.853 | 0.832 | 0.862 | 0.812 | 0.866 |
| hm+tourn, no legacy | Weng-Lin, queen/drone split | 0.869 | 0.904 | 0.836 | 0.856 | 0.832 | 0.855 | 0.810 | 0.864 |
| hm+tourn | *games* | 655 | 919 | 1384 | 1914 | 1761 | 1833 | 952 | 1508 |
| hm+tourn, no legacy | *games* | 655 | 919 | 1384 | 1914 | 1761 | 1833 | 952 | 1508 |

