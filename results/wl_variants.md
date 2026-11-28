# Weng–Lin variants: first-speed-warrior credit and skill decay

Production stream, 23,462 games; 9,360 have a known first speed warrior (event logs through the end of the export, logged-in drones only). Each half-year 2023+ is scored with settings chosen on the previous 365 days. Fixed: sigma0=0.25, sigma0_queen=1, tau=0, queen_weight=2, k_side=0.01, split_roles=True.

| Variant | HM LL | Δ vs base [95% CI] | Tournament LL | Δ vs base [95% CI] |
|---|---|---|---|---|
| base | 0.6050 | +0.0000 [+0.0000, +0.0000] | 0.5924 | +0.0000 [+0.0000, +0.0000] |
| +sw | 0.6015 | -0.0035 [-0.0072, +0.0002] | 0.5937 | +0.0012 [-0.0003, +0.0027] |
| +decay | 0.6028 | -0.0022 [-0.0049, +0.0003] | 0.5916 | -0.0009 [-0.0024, +0.0008] |
| +both | 0.6001 | -0.0049 [-0.0094, -0.0006] | 0.5909 | -0.0015 [-0.0038, +0.0006] |

## Settings chosen per half-year (tournament rows)

| Variant | Period | sw_credit | mu half-life (days) | tau_day | legacy_queen_p |
|---|---|---|---|---|---|
| base | 2023H1 | 0 | inf | 0.01 | 0.0 |
| base | 2023H2 | 0 | inf | 0.01 | 0.0 |
| base | 2024H1 | 0 | inf | 0.01 | 2.0 |
| base | 2024H2 | 0 | inf | 0.01 | 2.0 |
| base | 2025H1 | 0 | inf | 0.03 | 2.0 |
| base | 2025H2 | 0 | inf | 0.01 | 0.0 |
| base | 2026H1 | 0 | inf | 0 | 0.0 |
| base | 2026H2 | 0 | inf | 0.01 | 2.0 |
| +sw | 2023H1 | 5 | inf | 0.01 | 0.0 |
| +sw | 2023H2 | 5 | inf | 0 | 0.0 |
| +sw | 2024H1 | 5 | inf | 0.01 | 2.0 |
| +sw | 2024H2 | 5 | inf | 0.01 | 2.0 |
| +sw | 2025H1 | 0.5 | inf | 0.03 | 2.0 |
| +sw | 2025H2 | 0 | inf | 0.01 | 0.0 |
| +sw | 2026H1 | 0 | inf | 0 | 0.0 |
| +sw | 2026H2 | 0 | inf | 0.01 | 2.0 |
| +decay | 2023H1 | 0 | inf | 0.01 | 0.0 |
| +decay | 2023H2 | 0 | inf | 0.01 | 0.0 |
| +decay | 2024H1 | 0 | 730 | 0.03 | 2.0 |
| +decay | 2024H2 | 0 | 1460 | 0.01 | 2.0 |
| +decay | 2025H1 | 0 | 1460 | 0.03 | 2.0 |
| +decay | 2025H2 | 0 | 1460 | 0.01 | 2.0 |
| +decay | 2026H1 | 0 | 1460 | 0.01 | 2.0 |
| +decay | 2026H2 | 0 | 2920 | 0.01 | 2.0 |
| +both | 2023H1 | 5 | inf | 0.01 | 0.0 |
| +both | 2023H2 | 5 | inf | 0 | 0.0 |
| +both | 2024H1 | 5 | 730 | 0.01 | 2.0 |
| +both | 2024H2 | 5 | 1460 | 0.01 | 2.0 |
| +both | 2025H1 | 2 | 1460 | 0.01 | 2.0 |
| +both | 2025H2 | 0 | 1460 | 0.01 | 2.0 |
| +both | 2026H1 | 0 | 1460 | 0.01 | 2.0 |
| +both | 2026H2 | 0 | 2920 | 0.01 | 2.0 |
