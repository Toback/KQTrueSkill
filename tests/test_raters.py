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


def test_side_rate_and_logistic_learn_a_bias():
    games = [make_game(i, BLUE, GOLD, i % 4 != 0, day=i) for i in range(40)]
    assert run(SideRate(prior=2), games)[-1] > 0.6
    assert run(RollingLogistic(refit_every=5), games)[-1] > 0.6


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
