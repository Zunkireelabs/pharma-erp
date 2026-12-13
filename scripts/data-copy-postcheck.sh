#!/usr/bin/env bash
# READ-ONLY checks after the live data copy (docs/data-copy-handover.md). Changes nothing. Prints no password.
# Run it in the server folder:  cd /home/zunkireelabs/devprojects/webapps/pharma-erp-prod && bash scripts/data-copy-postcheck.sh
# Send the WHOLE output back. (Local testing uses DC=..., PUBLIC=0.)
DC=${DC:-"docker compose"}
DOMAIN=${DOMAIN:-pharma-inventory.zunkireelabs.com}
PUBLIC=${PUBLIC:-1}
EXPECT_LOGO_SHA=ef8cdd2656e9a511
sha16() { { sha256sum 2>/dev/null || shasum -a 256; } | cut -c1-16; }
sql() { $DC exec -T backend bench --site frontend mariadb -N -B -e "$1" 2>/dev/null | tr '\t' ' '; }
line() { printf '%-46s %s\n' "$1" "$2"; }

echo "=== CHECKS $(date -u +%FT%TZ) (read-only) ==="
echo "--- containers (all should be Up / healthy; configurator and create-site are one-shot: Exited (0) is normal)"
$DC ps -a --format '{{.Service}} {{.Status}}' | sort
echo "--- 1 apps (expect frappe 16.61.0, erpnext 16.61.0, zunkiree_pharma 0.1.0)"
$DC exec -T backend bench --site frontend list-apps | sed '/^$/d'
echo "--- 2 web"
line "ping inside (expect pong)" "$($DC exec -T frontend curl -s -H 'Host: frontend' http://127.0.0.1:8080/api/method/ping)"
if [ "$PUBLIC" = 1 ]; then
  line "ping https (expect pong)" "$(curl -s https://$DOMAIN/api/method/ping)"
  line "login page https (expect 200)" "$(curl -s -o /dev/null -w '%{http_code}' https://$DOMAIN/login)"
  line "logo https code / type (expect 200 image/png)" "$(curl -s -o /dev/null -w '%{http_code} %{content_type}' https://$DOMAIN/files/zunkiree-logo-main.png)"
  line "logo https sha256 prefix (expect $EXPECT_LOGO_SHA)" "$(curl -s https://$DOMAIN/files/zunkiree-logo-main.png | sha16)"
  line "brand.js served (expect 200)" "$(curl -s -o /dev/null -w '%{http_code}' https://$DOMAIN/assets/zunkiree_pharma/js/brand.js)"
fi
line "logo inside sha256 prefix (expect $EXPECT_LOGO_SHA)" "$($DC exec -T frontend curl -s -H 'Host: frontend' http://127.0.0.1:8080/files/zunkiree-logo-main.png | sha16)"
echo "--- 3 site config (names of keys and host_name only)"
line "site_config keys" "$($DC exec -T backend python3 -c "import json;print(sorted(json.load(open('sites/frontend/site_config.json'))))")"
line "host_name (expect https://$DOMAIN)" "$($DC exec -T backend python3 -c "import json;print(json.load(open('sites/frontend/site_config.json')).get('host_name'))")"
echo "--- 4 users: EVERY user is listed (no filter on the output), the count is cross-checked against tabUser"
echo
ROWS=$(sql "SELECT CONCAT('USERROW ', u.name, ' | enabled=', u.enabled, ' | ', u.user_type, ' | roles=', (SELECT COUNT(*) FROM \`tabHas Role\` h WHERE h.parent=u.name AND h.parenttype='User'), ' | ', IF(EXISTS(SELECT 1 FROM \`tabHas Role\` h WHERE h.parent=u.name AND h.parenttype='User' AND h.role='System Manager'),'SYSTEM-MANAGER','-'), ' | last_login=', IFNULL(u.last_login,'never'), ' | password-changed-on=', IFNULL(u.last_password_reset_date,'no date'), ' | ', IF(EXISTS(SELECT 1 FROM __Auth a WHERE a.doctype='User' AND a.name=u.name AND a.fieldname='password'),'password-set','NO-PASSWORD')) FROM tabUser u ORDER BY u.creation, u.name")
echo "$ROWS"
TOTAL=$(sql "SELECT COUNT(*) FROM tabUser")
LISTED=$(echo "$ROWS" | grep -c "USERROW ")
if [ "$TOTAL" = "$LISTED" ] && [ "$TOTAL" != 0 ]; then line "users in tabUser / listed above" "$TOTAL / $LISTED  (match)"; else line "users in tabUser / listed above" "$TOTAL / $LISTED  *** MISMATCH: STOP AND ASK ***"; fi
line "enabled users (not counting Guest)" "$(sql "SELECT COUNT(*) FROM tabUser WHERE enabled=1 AND name<>'Guest'")"
line "ENABLED SYSTEM MANAGERS: count (expect 1 = Administrator; 2 only if admin@gmail.com was kept WITH a new strong password)" "$(sql "SELECT COUNT(*) FROM tabUser u WHERE u.enabled=1 AND u.name<>'Guest' AND EXISTS(SELECT 1 FROM \`tabHas Role\` h WHERE h.parent=u.name AND h.parenttype='User' AND h.role='System Manager')")"
line "enabled System Managers: names" "$(sql "SELECT IFNULL(GROUP_CONCAT(u.name ORDER BY u.name SEPARATOR ', '),'none') FROM tabUser u WHERE u.enabled=1 AND u.name<>'Guest' AND EXISTS(SELECT 1 FROM \`tabHas Role\` h WHERE h.parent=u.name AND h.parenttype='User' AND h.role='System Manager')")"
line "FLAG enabled users with NO password (cannot log in)" "$(sql "SELECT IFNULL(GROUP_CONCAT(u.name SEPARATOR ', '),'none') FROM tabUser u WHERE u.enabled=1 AND u.name<>'Guest' AND NOT EXISTS(SELECT 1 FROM __Auth a WHERE a.doctype='User' AND a.name=u.name AND a.fieldname='password')")"
line "FLAG enabled users with no password-change date (information only)" "$(sql "SELECT IFNULL(GROUP_CONCAT(u.name SEPARATOR ', '),'none') FROM tabUser u WHERE u.enabled=1 AND u.name<>'Guest' AND u.last_password_reset_date IS NULL")"
line "test users enabled (expect 0)" "$(sql "SELECT COUNT(*) FROM tabUser WHERE name LIKE 'test-%' AND enabled=1")"
line "users with an API key (expect 0)" "$(sql "SELECT COUNT(*) FROM tabUser WHERE api_key IS NOT NULL AND api_key<>''")"
line "login sessions right now (small number ok)" "$(sql "SELECT COUNT(*) FROM tabSessions")"
echo "(The script cannot tell a weak password from a strong one. admin@gmail.com had a weak one: the owner sets a strong one or disables it.)"
echo "--- 5 settings (expect /files/zunkiree-logo-main.png on all four)"
line "Website Settings app_logo" "$(sql "SELECT value FROM tabSingles WHERE doctype='Website Settings' AND field='app_logo'")"
line "Website Settings favicon" "$(sql "SELECT value FROM tabSingles WHERE doctype='Website Settings' AND field='favicon'")"
line "Website Settings splash_image" "$(sql "SELECT value FROM tabSingles WHERE doctype='Website Settings' AND field='splash_image'")"
line "Navbar Settings app_logo" "$(sql "SELECT value FROM tabSingles WHERE doctype='Navbar Settings' AND field='app_logo'")"
line "Role Sales User home_page (expect empty)" "$(sql "SELECT IFNULL(home_page,'') FROM tabRole WHERE name='Sales User'")"
echo "--- 6 configuration that came with the copy"
line "Property Setter receipt warehouse in_list_view (expect 1: Warehouse is a column)" "$(sql "SELECT value FROM \`tabProperty Setter\` WHERE name='Purchase Receipt Item-warehouse-in_list_view'")"
line "Property Setter receipt conversion_factor in_list_view (expect 0)" "$(sql "SELECT value FROM \`tabProperty Setter\` WHERE name='Purchase Receipt Item-conversion_factor-in_list_view'")"
line "Custom Field receipt MRP label (expect MRP per unit bought)" "$(sql "SELECT label FROM \`tabCustom Field\` WHERE name='Purchase Receipt Item-custom_mrp_strip'")"
line "Custom Fields on Item: pcs/strips per" "$(sql "SELECT GROUP_CONCAT(fieldname ORDER BY fieldname) FROM \`tabCustom Field\` WHERE dt='Item' AND fieldname IN ('custom_pcs_per_strip','custom_strips_per_box')")"
line "Custom Sidebar records by module" "$(sql "SELECT GROUP_CONCAT(CONCAT(module,'=',n) SEPARATOR ', ') FROM (SELECT module, COUNT(*) n FROM \`tabCustom Sidebar\` GROUP BY module) x")"
line "Dock records (site layers) (expect 3)" "$(sql "SELECT COUNT(*) FROM tabDock WHERE standard=0")"
line "TEST- reports (expect 9)" "$(sql "SELECT COUNT(*) FROM tabReport WHERE name LIKE 'TEST-%'")"
line "TEST- Client Scripts (expect 14)" "$(sql "SELECT COUNT(*) FROM \`tabClient Script\` WHERE name LIKE 'TEST-%'")"
line "Print Format Zunkiree Bill exists (expect 1)" "$(sql "SELECT COUNT(*) FROM \`tabPrint Format\` WHERE name='Zunkiree Bill'")"
line "Company (name / abbr)" "$(sql "SELECT GROUP_CONCAT(CONCAT(name,' / ',abbr) SEPARATOR ', ') FROM tabCompany")"
echo "--- 7 data counts (expect Sales Invoice 30+, Purchase Receipt 35+, Item 18+, Stock Ledger Entry 64+)"
line "Sales Invoice / Purchase Receipt / Item / SLE" "$(sql "SELECT CONCAT((SELECT COUNT(*) FROM \`tabSales Invoice\`),' / ',(SELECT COUNT(*) FROM \`tabPurchase Receipt\`),' / ',(SELECT COUNT(*) FROM tabItem),' / ',(SELECT COUNT(*) FROM \`tabStock Ledger Entry\`))")"
line "POS shifts OPEN now (expect POS-OPE-2026-00006, do NOT close)" "$(sql "SELECT IFNULL(GROUP_CONCAT(name),'none') FROM \`tabPOS Opening Entry\` WHERE status='Open' AND docstatus=1")"
echo "--- 8 background jobs"
$DC exec -T backend bench --site frontend doctor 2>&1 | sed '/^$/d' | head -14
echo "=== END ==="
