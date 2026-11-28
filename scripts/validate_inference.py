"""Check tournament lineup inference against games where all 10 seats were logged in.

Hides each such game's own logins (and its own contribution to team queen votes
and appearance counts), infers its lineup from rosters and the team's other
games, and compares with who actually played. Writes results/inference_check.json.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.data import load_games  # noqa: E402
from kqtrueskill.tournament import is_anonymous, load_tournament_games  # noqa: E402


def main() -> None:
    hm = {g.id: g for g in load_games()}
    hm_tourn = {gid for gid, g in hm.items() if g.tournament_match_id}
    games, stats = load_tournament_games()
    hidden, _ = load_tournament_games(hide_logins_for=hm_tourn)
    checked = [g for g in hidden if g.id in hm_tourn]
    q_ok = d_ok = d_n = 0
    for g in checked:
        actual = hm[g.id]
        for inf, act in ((g.blue, actual.blue), (g.gold, actual.gold)):
            q_ok += inf.queen == act.queen
            for d in inf.drones:
                if not is_anonymous(d):
                    d_n += 1
                    d_ok += d in act.drones
    out = {
        "logged_in_tournament_games": len(hm_tourn), "checked_games": len(checked),
        "queen_correct": q_ok / (2 * len(checked)), "drone_correct": d_ok / d_n,
        "stats": {k: dict(v) if isinstance(v, dict) else v for k, v in vars(stats).items()
                  if k not in ("dropped_games", "tournament_of")},
    }
    Path("results").mkdir(exist_ok=True)
    Path("results/inference_check.json").write_text(json.dumps(out, indent=1))
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
