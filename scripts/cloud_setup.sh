#!/bin/bash
# Prepare a fresh Claude Code on the web container for the KQTrueSkill refresh.
#
# Use as the environment's setup script (it runs as root after the repos are cloned):
#
#     bash KQTrueSkill/scripts/cloud_setup.sh
#
# 1. installs the Python requirements;
# 2. builds the Rust kernel kqfast (cargo ships in the image under /root/.cargo);
# 3. clones the public data repo rrenaud/kq_tournament_sheets into KQ_DATA_ROOT if it isn't
#    there (shallow; ~25 MB download). The HiveMind export isn't needed: prep reads the slim
#    snapshot in data/hivemind_slim/ (KQ_HM=slim) when the export is missing.
#
# Environment variables (set them on the environment, not here):
#   KQ_DATA_ROOT   where kq_tournament_sheets/ (and optionally KQ_hivemind_data/) live;
#                  default: the directory that holds this repo
#   KQ_HM=slim     run prep from the HiveMind snapshot instead of the full export
# Idempotent: safe to run again in an existing container.
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd)
DATA_ROOT=${KQ_DATA_ROOT:-$(dirname "$REPO")}
PY=${PY:-python3}

echo "== python packages"
$PY -m pip install --quiet -r "$REPO/requirements.txt"

echo "== Rust kernel (kqfast)"
export PATH="$HOME/.cargo/bin:/root/.cargo/bin:$PATH"
if ! command -v cargo >/dev/null; then
    echo "cargo not found; the fit stage will need KQ_ALLOW_SLOW=1" >&2
else
    (cd "$REPO/fast" && $PY -m maturin build --release --quiet --out "$REPO/fast/target/wheels" \
        && $PY -m pip install --quiet --force-reinstall "$REPO"/fast/target/wheels/kqfast-*.whl)
    $PY -c "import kqfast" && echo "kqfast ok"
fi

echo "== data under $DATA_ROOT"
if [ ! -d "$DATA_ROOT/kq_tournament_sheets" ]; then
    git clone --quiet --depth 1 https://github.com/rrenaud/kq_tournament_sheets "$DATA_ROOT/kq_tournament_sheets"
fi
for d in kq_tournament_sheets KQ_hivemind_data; do
    if [ -d "$DATA_ROOT/$d" ]; then echo "  found $d"; else echo "  missing $d"; fi
done
echo "setup done; run: KQ_DATA_ROOT=$DATA_ROOT scripts/refresh_all.sh"
