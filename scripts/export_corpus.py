"""Write data/corpus/ (kqtrueskill/corpus.py): the rating stream as a small checked-in file,
so raters can be fit and evaluated without the HiveMind export. Run at the end of a refresh.

    python scripts/export_corpus.py
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.corpus import CORPUS, write_corpus  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402


def main() -> None:
    games, stats = load_stream()
    names = {}
    for g in json.load(open("results/games.json")):
        for side in ("blue", "gold"):
            for x in g[side]:
                if x["id"] is not None:
                    names[x["id"]] = x["name"]
    for p in json.load(open("results/ratings.json"))["players"]:
        names.setdefault(p["id"], p["name"])
    write_corpus(games, stats, names)
    size = sum(f.stat().st_size for f in CORPUS.iterdir()) / 1e6
    print(f"wrote {CORPUS}: {len(games)} games, {size:.1f} MB")


if __name__ == "__main__":
    main()
