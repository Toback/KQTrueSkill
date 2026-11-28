#!/usr/bin/env bash
# Push the built static site (site/, from scripts/build_site.py) to the gh-pages branch of
# rrenaud/KQTrueSkill, which GitHub Pages serves at https://rrenaud.github.io/KQTrueSkill/.
# The branch holds only the built site; the project's code is not pushed.
set -euo pipefail
cd "$(dirname "$0")/.."
PUB=${PUB:-$HOME/projects/KQTrueSkill-pages}
REMOTE=https://github.com/rrenaud/KQTrueSkill.git
[ -f site/index.html ] || { echo "build the site first: python scripts/build_site.py" >&2; exit 1; }
if [ ! -d "$PUB/.git" ]; then
  git init -q -b gh-pages "$PUB"
  git -C "$PUB" remote add origin "$REMOTE"
  if git -C "$PUB" fetch -q origin gh-pages 2>/dev/null; then git -C "$PUB" reset -q --soft FETCH_HEAD; fi
fi
rsync -a --delete --exclude .git site/ "$PUB"/
git -C "$PUB" add -A
if git -C "$PUB" diff --cached --quiet; then echo "site unchanged"; exit 0; fi
git -C "$PUB" commit -q -F - <<MSG
Site build $(TZ=America/Los_Angeles date '+%Y-%m-%d %H:%M %Z')

Co-Authored-By: Claude Opus 5.5 <noreply@anthropic.com>
Claude-Session: https://claude.ai/code/session_01CTSFsGfzdMwtet5NsG8u5m
MSG
git -C "$PUB" push -q origin gh-pages
echo "pushed $(git -C "$PUB" rev-parse --short HEAD) to gh-pages"
