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
