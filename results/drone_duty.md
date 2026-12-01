# Drone duty and warriors who drone (log loss in bits, 2023+)

Drone rate = share of game time not as a warrior, from earlier event logs, shrunk toward the mean (0.59) with 10 pseudo-games. On each team the drone with the highest rate is the designated drone (duty D = its rate); the other three are the warriors. Two terms are tested on top of production Weng-Lin, each tuned per half-year: a penalty when D is below a threshold t, and a term in the warriors' mean drone rate.

| Term | Games | n | Weng-Lin | With term | Δ [95% CI] |
|---|---|---|---|---|---|
| drone duty | logged-in | 2,592 | 0.8656 | 0.8656 | +0.0000 [+0.0000, +0.0000] |
| drone duty | tournament | 10,926 | 0.8478 | 0.8478 | +0.0000 [+0.0000, +0.0000] |
| drone duty | logged-in, a team with D < 0.6 | 705 | 0.8264 | 0.8264 | +0.0000 [+0.0000, +0.0000] |
| drone duty | tournament, a team with D < 0.6 | 4,869 | 0.8355 | 0.8355 | +0.0000 [+0.0000, +0.0000] |
| warriors' drone rate | logged-in | 2,592 | 0.8656 | 0.8622 | -0.0035 [-0.0084, +0.0022] |
| warriors' drone rate | tournament | 10,926 | 0.8478 | 0.8442 | -0.0036 [-0.0058, -0.0014] |
| warriors' drone rate | logged-in, a team with D < 0.6 | 705 | 0.8264 | 0.8251 | -0.0013 [-0.0105, +0.0070] |
| warriors' drone rate | tournament, a team with D < 0.6 | 4,869 | 0.8355 | 0.8355 | +0.0000 [-0.0031, +0.0029] |

Weng-Lin + drone duty, chosen per half-year: 2023H1 beta=0.0, threshold=0.6; 2023H2 beta=0.0, threshold=0.6; 2024H1 beta=0.0, threshold=0.6; 2024H2 beta=0.0, threshold=0.6; 2025H1 beta=0.0, threshold=0.6; 2025H2 beta=0.0, threshold=0.6; 2026H1 beta=0.0, threshold=0.6; 2026H2 beta=0.0, threshold=0.6

Weng-Lin + warriors' drone rate, chosen per half-year: 2023H1 beta_warriors=1.5; 2023H2 beta_warriors=3; 2024H1 beta_warriors=3; 2024H2 beta_warriors=2; 2025H1 beta_warriors=2; 2025H2 beta_warriors=2; 2026H1 beta_warriors=3; 2026H2 beta_warriors=3

Team duty D across rated games: median 0.71; 24% of team-games below 0.6. Warriors' mean drone rate: median 0.53, middle half 0.50–0.57.
