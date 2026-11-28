import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from kqtrueskill.legacy import interleave, scene_key
from legacy_import import variant  # noqa: E402


def test_variant_spellings():
    assert variant("Mike Dunn", "Mike Dunnnn")
    assert variant("Chris Cads", "Chris Cadayona")
    assert variant("Anna", "Anna Willoughby")
    assert not variant("Dylan Lee", "Dylan Conrad")
    assert not variant("Andy Laber", "Andrew Kelley")


def test_scene_key():
    assert scene_key("NY") == "NYC"
    assert scene_key(" pdx") == "PDX"
    assert scene_key("CLMSP [Charlottapolis]") == "CLMSP"


def test_interleave_keeps_score():
    for w1, w2 in [(2, 0), (2, 1), (1, 3), (3, 2), (0, 0)]:
        r = interleave(w1, w2)
        assert (sum(r), len(r) - sum(r)) == (w1, w2)
    assert interleave(2, 1) == [True, False, True]


def test_weng_lin_legacy_games_use_one_rating_and_seed_roles():
    import pandas as pd
    from kqtrueskill.data import Game, Team
    from kqtrueskill.raters import WengLin

    t = pd.Timestamp("2019-01-01", tz="UTC")
    a, b = Team(1, (2, 3, 4, 5)), Team(6, (7, 8, 9, 10))
    r = WengLin(sigma0=0.25, sigma0_queen=1, queen_weight=2, legacy_queen_p=2.0)
    for k in range(5):
        r.update(Game(-k - 1, t, t, "legacy", "", True, "legacy:X", None, a, b, source="legacy"))
    assert set(r.mu) == {(u, "legacy") for u in range(1, 11)}
    assert r.mu[(1, "legacy")] == r.mu[(2, "legacy")] > 0  # equal weights: no queen guess
    later = t + pd.Timedelta(days=900)
    mu, var = r._prior((1, "queen"), later.timestamp() / 86400)
    assert mu == r.mu[(1, "legacy")] and var == 1.0


def test_confident_inferred_queen_uses_split_roles():
    import pandas as pd
    from kqtrueskill.data import Game, Team, seats

    t = pd.Timestamp("2019-01-01", tz="UTC")
    a, b = Team(1, (2, 3, 4, 5)), Team(6, (7, 8, 9, 10))
    g = Game(-1, t, t, "legacy", "", True, "legacy:X", None, a, b, source="legacy",
             blue_queen_p=0.9, gold_queen_p=0.5)
    assert seats(g, a, 0.8) == a.members()
    assert seats(g, b, 0.8) == [(u, "legacy") for u in range(6, 11)]
