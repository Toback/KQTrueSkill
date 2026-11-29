import math

import numpy as np
import pandas as pd
import pytest

from kqtrueskill.data import Game, Team
from kqtrueskill.harness import block_bootstrap_diff, run, warm_mask
from kqtrueskill.raters import RATERS, Elo, RollingLogistic, SideRate, WengLin


def make_game(gid, blue, gold, blue_won, day=0, map_="map_day"):
    t = pd.Timestamp("2025-01-01", tz="UTC") + pd.Timedelta(days=day)
    return Game(gid, t, t + pd.Timedelta(minutes=2), map_, "military", blue_won, "cab", None,
                Team(blue[0], tuple(blue[1:])), Team(gold[0], tuple(gold[1:])))


BLUE, GOLD = [1, 2, 3, 4, 5], [6, 7, 8, 9, 10]


def swapped(g):
    return Game(g.id, g.start, g.end, g.map, g.win_condition, not g.blue_won, g.cabinet, None,
                g.gold, g.blue)


@pytest.mark.parametrize("rater", [
    Elo(k_side=0), WengLin(k_side=0, queen_weight=1.7, sigma0_queen=2.0, tau_day=0.05),
])
def test_team_swap_symmetry(rater):
    rng = np.random.default_rng(0)
    for i in range(50):
        ids = rng.permutation(14)[:10]
        g = make_game(i, list(ids[:5]), list(ids[5:]), bool(rng.integers(2)), day=i)
        assert rater.predict(g) == pytest.approx(1 - rater.predict(swapped(g)))
        rater.update(g)


def test_wenglin_winners_gain_and_uncertainty_shrinks():
    r = WengLin(k_side=0, queen_weight=2.0)
    g = make_game(0, BLUE, GOLD, True)
    r.update(g)
    for uid in BLUE:
        role = "queen" if uid == BLUE[0] else "drone"
        assert r.mu[(uid, role)] > 0 and r.var[(uid, role)] < 1.0
    for uid in GOLD:
        role = "queen" if uid == GOLD[0] else "drone"
        assert r.mu[(uid, role)] < 0
    # weighted queen absorbs more of the update than a drone
    assert r.mu[(1, "queen")] > r.mu[(2, "drone")]


def test_wenglin_inactivity_inflates_variance():
    r = WengLin(tau_day=0.1)
    r.update(make_game(0, BLUE, GOLD, True, day=0))
    assert r._prior((1, "queen"), day=r._day(make_game(1, BLUE, GOLD, True, day=100)))[1] > \
        r._prior((1, "queen"), day=r._day(make_game(1, BLUE, GOLD, True, day=1)))[1]


def test_split_roles_shares_rating_across_roles():
    r = Elo(split_roles=False, k_side=0)
    r.update(make_game(0, BLUE, GOLD, True))
    # user 2 played drone; as queen they should already carry that rating
    g = make_game(1, [2, 11, 12, 13, 14], [15, 16, 17, 18, 19], True)
    assert r.predict(g) > 0.5
    assert Elo(split_roles=True).predict(g) == 0.5


def test_side_rate_learns_a_bias():
    games = [make_game(i, BLUE, GOLD, i % 4 != 0, day=i) for i in range(40)]
    assert run(SideRate(prior=2), games)[-1] > 0.6


def test_logistic_learns_a_bias():
    pytest.importorskip("sklearn")  # RollingLogistic is benchmark-only; prep and production fits don't need it
    games = [make_game(i, BLUE, GOLD, i % 4 != 0, day=i) for i in range(40)]
    assert run(RollingLogistic(refit_every=5), games)[-1] > 0.6


def test_run_grids_matches_running_each_config():
    from kqtrueskill.harness import expand_grid, run_grids
    rng = np.random.default_rng(3)
    streams = [[make_game(i, *np.split(rng.permutation(30)[:10], 2), bool(rng.integers(2)), day=i // 5)
                for i in range(n)] for n in (60, 90)]
    jobs = [("SideRate", {"prior": [2, 10]}, streams[0]), ("WengLin", {"tau": [0, 0.05]}, streams[1]),
            ("Elo", {"k_drone": [0.05]}, streams[0]), ("SideRate", {"prior": [5]}, streams[1])]
    for (name, grid, games), (configs, preds) in zip(jobs, run_grids(jobs, workers=2)):
        assert configs == expand_grid(grid) and preds.shape == (len(configs), len(games))
        for c, p in zip(configs, preds):
            np.testing.assert_array_equal(p, run(RATERS[name](**c), games))


def test_warm_mask_counts_prior_role_games():
    games = [make_game(i, BLUE, GOLD, True, day=i) for i in range(3)]
    assert warm_mask(games, 2).tolist() == [False, False, True]


def test_block_bootstrap_ci_contains_mean():
    rng = np.random.default_rng(1)
    a, b = rng.random(200), rng.random(200)
    d, lo, hi = block_bootstrap_diff(a, b, np.arange(200) // 10)
    assert lo < d < hi and math.isclose(d, (a - b).mean())


def test_registry():
    assert set(RATERS) == {"SideRate", "Elo", "WengLin", "RollingLogistic"}


def test_sw_credit_moves_more_to_first_speed_warrior_without_changing_team_total():
    import pandas as pd
    from kqtrueskill.data import Game, Team
    from kqtrueskill.raters import WengLin

    t = pd.Timestamp("2024-01-01", tz="UTC")
    g = Game(1, t, t, "map_day", "military", True, "c", None, Team(1, (2, 3, 4, 5)), Team(6, (7, 8, 9, 10)),
             first_sw=frozenset({2}))
    plain, boosted = WengLin(queen_weight=2), WengLin(queen_weight=2, sw_credit=1.0)
    plain.update(g)
    boosted.update(g)
    assert boosted.mu[(2, "drone")] > plain.mu[(2, "drone")]
    assert boosted.mu[(3, "drone")] < plain.mu[(3, "drone")]
    team = lambda r: 2 * r.mu[(1, "queen")] + sum(r.mu[(u, "drone")] for u in (2, 3, 4, 5))  # noqa: E731
    assert abs(team(boosted) - team(plain)) < 1e-12


def test_mu_decays_with_days_off():
    from kqtrueskill.raters import WengLin

    r = WengLin(mu_halflife_days=100)
    r.mu[(1, "drone")], r.var[(1, "drone")], r.last_seen[(1, "drone")] = 1.0, 0.1, 0.0
    assert abs(r._prior((1, "drone"), 100.0)[0] - 0.5) < 1e-12
