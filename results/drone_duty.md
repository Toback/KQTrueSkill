# Drone work and warriors who drone (log loss in bits, 2023+)

Averages per drone seat: 0.59 of game time not as a warrior, 1.07 berries, 107 px of snail. Drone work = berries and snail relative to those averages (1 = average). Each variant's betas are tuned per half-year; production Weng-Lin otherwise.

| Variant | Games | n | Weng-Lin | With terms | Δ [95% CI] |
|---|---|---|---|---|---|
| warriors' time | logged-in | 2,592 | 0.8647 | 0.8618 | -0.0029 [-0.0078, +0.0028] |
| warriors' time | tournament | 10,926 | 0.8475 | 0.8443 | -0.0033 [-0.0055, -0.0011] |
| drone work | logged-in | 2,592 | 0.8647 | 0.8644 | -0.0003 [-0.0020, +0.0009] |
| drone work | tournament | 10,926 | 0.8475 | 0.8478 | +0.0002 [-0.0002, +0.0007] |
| drone work + warriors' time | logged-in | 2,592 | 0.8647 | 0.8612 | -0.0035 [-0.0084, +0.0020] |
| drone work + warriors' time | tournament | 10,926 | 0.8475 | 0.8446 | -0.0029 [-0.0052, -0.0007] |
| drone work + drone time + warriors' time | logged-in | 2,592 | 0.8647 | 0.8567 | -0.0080 [-0.0145, -0.0011] |
| drone work + drone time + warriors' time | tournament | 10,926 | 0.8475 | 0.8444 | -0.0031 [-0.0063, +0.0001] |
| no productive drone (penalty) | logged-in | 2,592 | 0.8647 | 0.8651 | +0.0004 [+0.0000, +0.0009] |
| no productive drone (penalty) | tournament | 10,926 | 0.8475 | 0.8477 | +0.0001 [-0.0001, +0.0004] |

warriors' time, chosen per half-year: 2023H1 b_wtime=1; 2023H2 b_wtime=3; 2024H1 b_wtime=3; 2024H2 b_wtime=2; 2025H1 b_wtime=2; 2025H2 b_wtime=2; 2026H1 b_wtime=3; 2026H2 b_wtime=3

drone work, chosen per half-year: 2023H1 b_dwork=0.05; 2023H2 b_dwork=0; 2024H1 b_dwork=0; 2024H2 b_dwork=0; 2025H1 b_dwork=0; 2025H2 b_dwork=0; 2026H1 b_dwork=0; 2026H2 b_dwork=0

drone work + warriors' time, chosen per half-year: 2023H1 b_dwork=0.05, b_wtime=1; 2023H2 b_dwork=0.05, b_wtime=3; 2024H1 b_dwork=0.05, b_wtime=3; 2024H2 b_dwork=0, b_wtime=2; 2025H1 b_dwork=0, b_wtime=2; 2025H2 b_dwork=0, b_wtime=2; 2026H1 b_dwork=0, b_wtime=3; 2026H2 b_dwork=0, b_wtime=3

drone work + drone time + warriors' time, chosen per half-year: 2023H1 b_dwork=0.2, b_dtime=2, b_wtime=1; 2023H2 b_dwork=0.2, b_dtime=2, b_wtime=4; 2024H1 b_dwork=0.2, b_dtime=2, b_wtime=3; 2024H2 b_dwork=0.1, b_dtime=1, b_wtime=2; 2025H1 b_dwork=0.1, b_dtime=2, b_wtime=2; 2025H2 b_dwork=0.2, b_dtime=3, b_wtime=2; 2026H1 b_dwork=0.1, b_dtime=1, b_wtime=3; 2026H2 b_dwork=0.1, b_dtime=1, b_wtime=3

no productive drone (penalty), chosen per half-year: 2023H1 b_duty=0.5, threshold=2; 2023H2 b_duty=0, threshold=0.5; 2024H1 b_duty=0, threshold=0.5; 2024H2 b_duty=0, threshold=0.5; 2025H1 b_duty=0, threshold=0.5; 2025H2 b_duty=0, threshold=0.5; 2026H1 b_duty=0, threshold=0.5; 2026H2 b_duty=0, threshold=0.5

Designated drone's work: median 3.40, middle half 2.34–4.80. Warriors' time not as a warrior: median 0.53, middle half 0.50–0.57.
