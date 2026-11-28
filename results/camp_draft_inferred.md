# Camp KQ inferred draft order

Pick-order heuristic validated on BB Remix 2021 (76% of drafted players matched to a rating id).

BB Remix speed-first rate: a team's first non-captain pick vs. its later picks: 0.501 (n=12) vs 0.399 (n=31).

| speed weight b | mean within-team Spearman (pick order vs score) | first pick predicted correctly |
|---|---|---|
| 0 | 0.464 | 65% |
| 0.25 | 0.487 | 65% |
| 0.5 | 0.464 | 65% |
| 0.75 | 0.393 | 59% |
| 1.0 | 0.358 | 47% |
| 1.5 | 0.311 | 47% |
| 2.0 | 0.275 | 47% |

Using b = 0.25.

BB Remix captain slot vs. captain queen seat_win (slot 1 picks first):

| slot | captain | queen seat_win | match |
|---|---|---|---|
| 1 | Dre | 0.5 | exact |
| 2 | Cesar | 0.496 | exact |
| 3 | Nick | 0.5 | exact-ambiguous(8) |
| 4 | Dan | 0.5 | exact |
| 5 | Master Joe |  | unmatched |
| 6 | Rob | 0.674 | first-name |
| 7 | Crystal |  | unmatched |
| 8 | Alexander | 0.5 | exact |
| 9 | BrianL |  | unmatched |
| 10 | Burton |  | unmatched |
| 11 | Toshi | 0.564 | exact |
| 12 | Eduardo | 0.759 | exact |
| 13 | Bert | 0.5 | exact |
| 14 | Alyssa | 0.526 | alias |
| 15 | Jess | 0.461 | exact |
| 16 | Chase | 0.464 | exact |
| 17 | Arde | 0.602 | exact |

Caveats: ratings are final (data_end 2026-01-14), so Camp 2024 results leak into them, and Camp 2026 happened after data_end. Camp 2026 Hivemind rosters are incomplete (2–8 entries per team). Camp format assumed the same for both years: R1, R2 and R4 go weakest queen first; R3 snakes.
