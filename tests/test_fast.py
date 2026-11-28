"""The Rust engine (rust/, module kqrate) reproduces the Python raters."""

import numpy as np
import pytest

from kqtrueskill import fast
from kqtrueskill.harness import run, run_grid
from kqtrueskill import raters
from kqtrueskill.raters import RATERS, RollingLogistic
from test_raters import make_game

pytestmark = pytest.mark.skipif(fast.kqrate is None, reason="kqrate extension not built (pip install ./rust)")


def random_games(n=600, players=40, seed=0):
    rng = np.random.default_rng(seed)
    skill = rng.normal(0, 1, players)
    games = []
    for i in range(n):
        ids = rng.permutation(players)[:10]
        z = skill[ids[:5]].sum() - skill[ids[5:]].sum()
        games.append(make_game(i, list(ids[:5]), list(ids[5:]), bool(rng.random() < 1 / (1 + np.exp(-z))),
                               day=i // 20, map_=["map_day", "map_night", "map_dusk"][i % 3]))
    return games


CASES = [
    ("SideRate", {"prior": 2}),
    ("SideRate", {"prior": 10, "per_map": True, "map_prior": 10}),
    ("Elo", {"k_drone": 0.05, "k_queen": 0.2, "k_side": 0.03, "split_roles": True}),
    ("Elo", {"k_drone": 0.035, "k_queen": 0.1, "k_side": 0.0, "split_roles": False}),
    ("WengLin", {"sigma0": 0.5, "sigma0_queen": 2, "tau": 0.02, "tau_day": 0.03, "queen_weight": 3,
                 "k_side": 0.01, "split_roles": True}),
    ("WengLin", {"sigma0": 1, "tau": 0, "queen_weight": 1, "k_side": 0.0, "split_roles": False}),
    ("WengLin", {}),
]


@pytest.mark.parametrize("name,params", CASES)
def test_rust_matches_python(name, params):
    games = random_games()
    py = run(RATERS[name](**params), games)
    rs = fast.run_configs(name, [params], games)[0]
    np.testing.assert_allclose(rs, py, rtol=0, atol=1e-12)


def test_rolling_logistic_matches_a_tightly_converged_sklearn(monkeypatch):
    """sklearn's default tol=1e-4 leaves P off by up to ~1e-2; converged, the two agree."""
    games = random_games(300, players=25)
    params = {"C": 0.3, "queen_scale": 2, "halflife_days": 5.0, "refit_every": 10}
    sk = raters.LogisticRegression
    monkeypatch.setattr(raters, "LogisticRegression", lambda **kw: sk(**{**kw, "tol": 1e-10, "max_iter": 10**5}))
    py = run(RollingLogistic(**params), games)
    rs = fast.run_configs("RollingLogistic", [params], games)[0]
    np.testing.assert_allclose(rs, py, rtol=0, atol=1e-4)


def test_run_grid_dispatches_and_python_engine_agrees(monkeypatch):
    games = random_games(200)
    grid = {"k_drone": [0.02, 0.1], "k_queen": [0.1, 0.4]}
    configs, rs = run_grid("Elo", grid, games, workers=2)
    monkeypatch.setenv("KQ_ENGINE", "python")
    assert not fast.available("Elo")
    configs2, py = run_grid("Elo", grid, games, workers=2)
    assert configs == configs2
    np.testing.assert_allclose(rs, py, rtol=0, atol=1e-12)


def test_unknown_param_is_rejected():
    with pytest.raises(ValueError):
        fast.config_matrix("Elo", [{"k_queen": 0.1, "bogus": 1}])
