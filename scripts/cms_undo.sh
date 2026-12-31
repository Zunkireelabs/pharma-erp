#!/usr/bin/env bash
# Removes the demo site `cms` and its web door, then proves the pharmacy is as it was. Deletes ONLY site cms (bench keeps a backup of it).
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/cms_env.sh

dc exec -T backend bash -c '[ ! -d sites/cms ] || bench drop-site cms --db-root-username=root --db-root-password="$MYSQL_ROOT_PASSWORD" --force'
dc rm -sf frontend-cms
# the undo lists stay as the record of what was made; the next build starts with fresh ones
stamp="$(date +%Y%m%d-%H%M%S)"
for f in "$SELLING_MANIFEST" "$PURCHASING_MANIFEST" "$PURCHASING_MANIFEST.project" "$FY_MANIFEST"; do
  [ ! -f "$f" ] || mv "$f" "$f.undone-$stamp"
done
python3 -I scripts/verify_cms.py --pharmacy-only
