#!/bin/bash
# Rebuild every result the dashboard shows, in dependency order. Then upload dashboard/data/*.json.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=~/envs/pytorch/bin/python
$PY -m pytest -q tests
$PY scripts/build_api_games.py  # 2026+ tournament games from the HiveMind API cache
$PY scripts/legacy_import.py   # old 2016-2020 spreadsheets (old/) linked to HiveMind accounts; feeds the rating stream
$PY scripts/legacy_queens.py > /dev/null   # who queened each old team -> data/legacy_queens.csv
$PY scripts/progressive.py > results/progressive.log
$PY scripts/validate_inference.py > /dev/null
$PY scripts/export_ratings.py
$PY scripts/export_player_stats.py
$PY scripts/export_teams.py
$PY scripts/export_aliases.py
$PY scripts/export_rating_history.py
$PY scripts/export_player_history.py
$PY scripts/kq50_report.py > /dev/null
[ -f results/seat_roles.parquet ] || $PY scripts/seat_roles.py
$PY scripts/queen_worklist.py > results/queen_worklist.log
$PY scripts/missing_games.py > results/missing_games.log
$PY scripts/missing_players.py > results/missing_players.log
$PY scripts/match_signups.py ~/projects/kq_tournament_sheets/sheets/2027-sf-draft/Sheet1.csv > results/sf_draft_match.log
$PY scripts/export_dashboard.py
echo refresh done
