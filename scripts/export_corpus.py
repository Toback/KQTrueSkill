"""Write data/corpus/ (kqtrueskill/corpus.py): the rating stream as a small checked-in file,
so raters can be fit and evaluated without the HiveMind export. The last data-prep step
(scripts/prep_data.sh): it needs no model outputs, and the fit stage can run from it alone.

    python scripts/export_corpus.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from kqtrueskill.corpus import CORPUS, write_corpus  # noqa: E402
from kqtrueskill.stream import load_stream  # noqa: E402
from kqtrueskill.tournament import display_names, is_anonymous  # noqa: E402


def main() -> None:
    games, stats = load_stream()
    names = {u: n for u, n in display_names()[0].items() if not is_anonymous(u)}
    write_corpus(games, stats, names)
    size = sum(f.stat().st_size for f in CORPUS.iterdir()) / 1e6
    print(f"wrote {CORPUS}: {len(games)} games, {size:.1f} MB")


if __name__ == "__main__":
    main()
