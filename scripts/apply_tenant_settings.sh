#!/bin/bash
# Runs INSIDE the backend container (cwd = the bench folder) on every deploy, after the backup and migrate: applies
# branding_app/zunkiree_pharma/zunkiree_pharma/tenant_settings.json to the sites listed there. No other site is touched.
# Usage: docker compose exec -T backend bash -s < scripts/apply_tenant_settings.sh
set -e
LISTED=$(env/bin/python -m zunkiree_pharma.tenant_settings)
for s in $LISTED; do
  echo "=== settings $s ==="
  [ -d "sites/$s" ] || { echo "ERROR: $s is in tenant_settings.json but there is no such site here"; exit 1; }
  bench --site "$s" execute zunkiree_pharma.tenant_settings.apply </dev/null
  bench --site "$s" clear-cache </dev/null
done
