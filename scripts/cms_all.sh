#!/usr/bin/env bash
# Builds the whole local demo site "CMS Construction" in one go; a failed step stops everything, and running it again continues.
# The setup scripts it calls default to the PHARMACY, so never run them for this site by hand.
set -euo pipefail
cd "$(dirname "$0")/.."

[ -f "$HOME/tenant-manifests/pharmacy-before.json" ] || { echo "first record the pharmacy: python3 -I scripts/verify_cms.py --save-pharmacy"; exit 1; }
for f in cms-selling cms-purchasing; do
  [ -f "$HOME/tenant-manifests/$f.json" ] || echo '{"created": [], "restore": [], "reset_perms": []}' > "$HOME/tenant-manifests/$f.json"
done

bash scripts/cms_up.sh
source scripts/cms_env.sh
python3 -I scripts/setup_company.py
python3 -I scripts/setup_fiscal_years.py
python3 -I scripts/setup_cms.py
python3 -I scripts/verify_cms.py
