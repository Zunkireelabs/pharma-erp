#!/bin/bash
# Runs INSIDE the backend container (cwd = the bench folder) on every deploy: updates EVERY business site.
# A new business needs no edit here or in the workflow: any folder in sites/ with a site_config.json is a site.
# Symlinks (address aliases, e.g. the old pharma-inventory.zunkireelabs.com -> frontend) are not sites: bench's own list skips them.
# Usage: docker compose exec -T -e PROD_DOMAIN=<domain of site "frontend"> backend bash -s < scripts/deploy_sites.sh
set -e
SITES=$(env/bin/python -c "import frappe.utils as u; print(*u.get_sites('sites'))")
[ -n "$SITES" ] || { echo "ERROR: no site found in sites/"; exit 1; }
for s in $SITES; do
  echo "=== site $s ==="
  # the site "frontend" keeps the domain from the repo variable; every other site is opened at its own folder name
  if [ "$s" = frontend ]; then H="$PROD_DOMAIN"; else H="$s"; fi
  # our branding app once per site, then the database to the new code
  bench --site "$s" list-apps | grep -q zunkiree_pharma || bench --site "$s" install-app zunkiree_pharma
  bench --site "$s" set-config host_name "https://$H"
  # without the progress bars: one bar is a single huge line and the Actions log stops there (later sites not shown).
  # pipefail so a failed migrate still fails the deploy.
  (set -o pipefail; bench --site "$s" migrate </dev/null | sed '/Updating DocTypes for/d')
  # a new site starts with the scheduler OFF (no background jobs): switch it on (safe to repeat)
  bench --site "$s" enable-scheduler
  bench --site "$s" clear-cache
done
