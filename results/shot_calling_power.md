# Could we detect a saturating shot-calling effect?

13% of players are planted as callers at random; a team with one or more gets +delta log-odds and extra callers add nothing. Weng-Lin is re-run on the simulated results, then each model is scored on the 11053 games from 2024-01-01. Negative Δ means the model beats the additive control. 0.1 log-odds is about 2.5 points of win probability in an even game.

The last columns look at matchups where exactly one team has a caller: how far the additive control's pregame prediction misses that team's actual win rate (percentage points; positive = the caller team wins more than predicted), and the weight the oracle learns for having a caller.

| delta | seed | teams with a caller | with 2+ | soft max vs control [95% CI] | oracle (labels) vs control [95% CI] | control's miss, caller vs none | same for oracle | oracle's caller weight |
|---|---|---|---|---|---|---|---|---|
| 0.0 | 0 | 43% | 9% | +0.0003 [-0.0001, +0.0007] | +0.0002 [-0.0000, +0.0004] | -0.2 (n=5588) | +0.2 | -0.011 |
| 0.0 | 1 | 41% | 9% | +0.0002 [-0.0003, +0.0007] | +0.0000 [-0.0004, +0.0004] | +0.8 (n=5133) | -0.2 | +0.018 |
| 0.1 | 0 | 43% | 9% | +0.0001 [-0.0004, +0.0006] | +0.0001 [-0.0000, +0.0003] | +0.6 (n=5588) | +0.2 | +0.030 |
| 0.1 | 1 | 41% | 9% | +0.0002 [-0.0003, +0.0007] | -0.0003 [-0.0009, +0.0003] | +1.7 (n=5133) | -0.2 | +0.064 |
| 0.2 | 0 | 43% | 9% | +0.0001 [-0.0004, +0.0006] | -0.0001 [-0.0004, +0.0002] | +1.4 (n=5588) | +0.4 | +0.072 |
| 0.2 | 1 | 41% | 9% | +0.0001 [-0.0004, +0.0005] | -0.0008 [-0.0016, +0.0000] | +2.7 (n=5133) | -0.1 | +0.111 |
| 0.3 | 0 | 43% | 9% | +0.0000 [-0.0005, +0.0005] | -0.0005 [-0.0011, +0.0000] | +2.3 (n=5588) | +0.4 | +0.117 |
| 0.3 | 1 | 41% | 9% | +0.0000 [-0.0004, +0.0005] | -0.0015 [-0.0026, -0.0004] | +3.6 (n=5133) | +0.0 | +0.148 |
| 0.5 | 0 | 43% | 9% | -0.0003 [-0.0009, +0.0003] | -0.0018 [-0.0028, -0.0009] | +3.8 (n=5588) | +0.5 | +0.192 |
| 0.5 | 1 | 41% | 9% | -0.0003 [-0.0009, +0.0003] | -0.0031 [-0.0046, -0.0016] | +4.9 (n=5133) | -0.1 | +0.210 |
