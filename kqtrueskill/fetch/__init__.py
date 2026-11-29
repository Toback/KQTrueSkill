"""The `fetch` stage: bring the tournament-sheets cache up to date from HiveMind and Challonge.

Moved here from kq_tournament_sheets/scripts (kqcache.py, fetch_recent_games.py,
fetch_match_games.py, hivemind_rosters.py, scrape_brackets.py, challonge_fetch.py,
placements.py), with the cache rooted at kqtrueskill.paths.SHEETS_DIR. Run it with
scripts/fetch.py (or `scripts/refresh_all.sh fetch`). Standard library only.
"""
