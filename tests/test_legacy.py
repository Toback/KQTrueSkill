import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from legacy_import import scene_key, variant  # noqa: E402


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
