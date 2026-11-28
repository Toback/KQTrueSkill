from collections import Counter

from kqtrueskill import legacy
from kqtrueskill.tournament import is_anonymous, norm_name


def test_legacy_datasets_parse_with_rostered_teams():
    matches = legacy.load_legacy_matches()
    assert len(matches) > 3000
    assert all(m.wins1 + m.wins2 > 0 for m in matches)
    assert matches == sorted(matches, key=lambda m: m.time)


def test_legacy_games_use_hivemind_queen_history(monkeypatch, tmp_path):
    matches = legacy.load_legacy_matches()[:40]
    monkeypatch.setattr(legacy, "load_legacy_matches", lambda _dir: matches)
    names = sorted({norm_name(p) for m in matches for r in (m.roster1, m.roster2) for p in r if p})
    hm = {n: {1000 + i} for i, n in enumerate(names)}
    # first named player on each roster is a HiveMind queen; everyone else drones
    queens = {next(iter(hm[norm_name(r[0])])) for m in matches for r in (m.roster1, m.roster2) if r[0]}
    qg = Counter({u: 20 for u in queens})
    lg = Counter({u: 30 for us in hm.values() for u in us})
    for f in ("game.csv", "usergame.csv"):
        (tmp_path / f).write_text("")
    monkeypatch.setattr(legacy, "hivemind_names", lambda *_: hm)
    monkeypatch.setattr(legacy, "queen_history", lambda *_: (qg, lg))
    games, stats = legacy.load_legacy_games(tmp_path, tmp_path)
    assert stats.kept_games == len(games) > 0
    by_match = Counter((g.cabinet, g.blue_team_name, g.gold_team_name) for g in games)
    assert sum(by_match.values()) == len(games)
    k, m = next((k, m) for k, m in enumerate(matches) if m.wins1 and m.wins2
                and len(m.roster1) == len(m.roster2) == 5 and m.roster1[0] and m.roster2[0])
    mg = [g for g in games if (g.id - legacy.LEGACY_GAME_ID_BASE) // 16 == k]
    wins1 = sum((g.blue_team_name == m.team1) == g.blue_won for g in mg)
    assert (wins1, len(mg) - wins1) == (m.wins1, m.wins2)
    for g in games:
        assert g.blue.queen in queens and g.gold.queen in queens
        assert not any(is_anonymous(u) for u in (g.blue.queen, g.gold.queen))
