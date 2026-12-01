# Notes for Claude sessions

Start with README.md: it explains the data, the refresh stages and the site.

## Facts about the event history (from the maintainer)

- **Camp KQ 2025 happened.** HiveMind has no Camp KQ 2025 tournament (Camp KQ 2023 is
  tournament 226, 2024 is 431, 2026 is 863; "Camp Free Play" (744) is an unrelated 2-team FPKQL
  event), and kq_tournament_sheets' master calendar doesn't list it either. Don't conclude it was
  skipped: its games are missing from the data (never tagged as tournament games, or not logged).
  A team list or bracket from the organizers is the way to add it.
- **Camp KQ 2023 has no HiveMind rosters** (27 teams, 0 roster players), so its lineups come from
  cabinet logins. A `data/roster_additions.csv` line for one of its teams replaces that team's
  login roster, so list the whole team (see Josh B's Team).

## Gotchas

- `data/known_queens.csv`, `data/player_aliases.csv` and `data/roster_additions.csv` mix CRLF and
  LF line endings. Append in the style of the existing lines; don't rewrite whole files with
  Python text I/O (it normalizes every line).
- pandas 3.x crashes in `read_hivemind` on the API supplement CSVs (usecols + mixed dtypes):
  use pandas 2.x (`pip install "pandas>=2.2,<3"`).
- In a cloud container, clone the public data repo next to this one and point at it:
  `git clone --depth 1 https://github.com/rrenaud/kq_tournament_sheets ../kq_tournament_sheets`,
  then `KQ_DATA_ROOT=.. KQ_HM=slim`.
- Keep `results/` consistent with the committed ratings: regenerating one report
  (e.g. `data_check.json`) from newer inputs without a full refresh makes pages contradict
  `teams.json` and `ratings.json`.
