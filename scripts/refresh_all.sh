#!/bin/bash
# Rebuild every result the dashboard shows, in dependency order. Then upload dashboard/data/*.json.
# Each step's wall time goes to stderr and results/refresh_times.log.
set -euo pipefail
cd "$(dirname "$0")/.."
PY=~/envs/pytorch/bin/python
: > results/refresh_times.log
rm -rf results/cache  # loaders cache games here (kqtrueskill/cache.py); start each refresh empty
step() {  # step NAME CMD...: run CMD and log its wall time
    local name=$1 t0=$SECONDS
    shift
    "$@"
    printf '%s\t%d\n' "$name" $((SECONDS - t0)) | tee -a results/refresh_times.log >&2
}
step pytest $PY -m pytest -q tests
step build_api_games $PY scripts/build_api_games.py  # 2026+ tournament games from the HiveMind API cache
step legacy_import $PY scripts/legacy_import.py   # old 2016-2020 spreadsheets (old/) linked to HiveMind accounts; feeds the rating stream
step legacy_queens $PY scripts/legacy_queens.py > /dev/null   # who queened each old team -> data/legacy_queens.csv
step progressive $PY scripts/progressive.py > results/progressive.log
step validate_inference $PY scripts/validate_inference.py > /dev/null
step export_ratings $PY scripts/export_ratings.py
step export_player_stats $PY scripts/export_player_stats.py
step export_teams $PY scripts/export_teams.py
step export_aliases $PY scripts/export_aliases.py
step export_rating_history $PY scripts/export_rating_history.py
step export_player_history $PY scripts/export_player_history.py
step kq50_report $PY scripts/kq50_report.py > /dev/null
[ -f results/seat_roles.parquet ] || step seat_roles $PY scripts/seat_roles.py
step queen_worklist $PY scripts/queen_worklist.py > results/queen_worklist.log
step missing_games $PY scripts/missing_games.py > results/missing_games.log
step missing_players $PY scripts/missing_players.py > results/missing_players.log
step match_signups $PY scripts/match_signups.py ~/projects/kq_tournament_sheets/sheets/2027-sf-draft/Sheet1.csv > results/sf_draft_match.log
step export_dashboard $PY scripts/export_dashboard.py
step export_corpus $PY scripts/export_corpus.py   # data/corpus: the stream as a checked-in file, to fit/evaluate without HiveMind data
echo refresh done
