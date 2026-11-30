#!/bin/bash
# The site is built and deployed by GitHub Actions (.github/workflows/pages.yml) from the
# committed results/*.json whenever master changes them. To publish: commit the refreshed
# results and push master. To redeploy without a commit:
set -euo pipefail
gh workflow run Pages --repo rrenaud/KQTrueSkill --ref master
echo "triggered the Pages workflow; watch it with: gh run list --workflow Pages --repo rrenaud/KQTrueSkill"
