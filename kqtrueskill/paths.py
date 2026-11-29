"""Where the inputs outside this repo live. Every external path derives from here.

KQ_DATA_ROOT (default ~/projects) holds the data checkouts:
  KQ_hivemind_data/         the HiveMind export (or its slim snapshot, see kqtrueskill/data.py)
  kq_tournament_sheets/     tournament sheets, HiveMind rosters/brackets cache, Challonge
  KQuity/                   optional game-quality scores (scripts/tournament_gaps.py)
KQ_SYNTH_DIR (default ~/killer-queen-synth-data-gen/data/derived): optional derived per-player
games for scripts/export_player_stats.py.
"""

from __future__ import annotations

import os
from pathlib import Path

DATA_ROOT = Path(os.environ.get("KQ_DATA_ROOT") or Path.home() / "projects").expanduser()
HIVEMIND_DIR = DATA_ROOT / "KQ_hivemind_data"
SHEETS_DIR = DATA_ROOT / "kq_tournament_sheets"
KQUITY_DIR = DATA_ROOT / "KQuity"
SYNTH_DIR = Path(os.environ.get("KQ_SYNTH_DIR") or Path.home() / "killer-queen-synth-data-gen/data/derived").expanduser()
