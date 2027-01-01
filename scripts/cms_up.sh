#!/usr/bin/env bash
# Starts the local stack with the second web door and makes the EMPTY site `cms`. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")/.."
source scripts/cms_env.sh

dc up -d
dc exec -T backend bash -c 'wait-for-it -t 120 db:3306 && wait-for-it -t 120 redis-cache:6379 && wait-for-it -t 120 redis-queue:6379'

# the admin password goes from .env into the container by name only: never printed, never on a command line of this Mac
ERP_ADMIN_PASSWORD="$(python3 -I -c 'import sys; sys.path.insert(0, "scripts"); import erp; print(erp.admin_password())')"
export ERP_ADMIN_PASSWORD
docker exec -e ERP_ADMIN_PASSWORD "$CONTAINER" bash -c '
  set -euo pipefail
  if [ -d sites/cms ]; then
    echo "site cms already exists, not created again"
  else
    bench new-site cms --install-app erpnext --mariadb-user-host-login-scope="%" --admin-password="$ERP_ADMIN_PASSWORD" \
      --db-root-username=root --db-root-password="$MYSQL_ROOT_PASSWORD"
  fi
  apps="$(bench --site cms list-apps)"
  grep -q "^erpnext" <<<"$apps" || { echo "site cms is half made: run scripts/cms_undo.sh, then try again"; exit 1; }
  grep -q "^zunkiree_pharma" <<<"$apps" || bench --site cms install-app zunkiree_pharma
  bench --site cms enable-scheduler
  bench --site cms set-config zk_show_flow 1  # the Flow button, this site only (off again: set-config zk_show_flow 0, then clear-cache)
  # the "business name + Change" box on the sign-in page, back to the local start page (off: set-config business_name None)
  # a stack built before PR 26: empty the Javascript field in Website Script once
  bench --site cms set-config business_name cms
  bench --site cms set-config start_page_url http://127.0.0.1:8090
'

# prove that :8081 is the cms site and not the pharmacy, BEFORE any setup script writes
python3 -I - <<'PY'
import sys, time
sys.path.insert(0, "scripts")
import erp
assert erp.BASE.endswith(":8081"), erp.BASE
for _ in range(30):
    try:
        if erp.call("GET", "/api/method/ping").get("message") == "pong":
            break
    except OSError:
        pass
    time.sleep(2)
erp.login()
r = erp.get("Company", limit_page_length=0)
names = [c["name"] for c in r["data"]]
if "Test Pharmacy" in names:
    sys.exit("STOP: :8081 shows the PHARMACY site")
print(":8081 is not the pharmacy; companies:", names)
PY
