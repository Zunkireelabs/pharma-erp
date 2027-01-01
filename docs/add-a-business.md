# Add a business (a new empty tenant) to Zunkiree ERP

What this is: the tested local recipe for a new, empty shop (example: Nexa Pharmacy, short code NP). Proven on 2026-12-13 on a throwaway stack with image
`zunkiree/pharma:v16.61.0-11`: 0 TEST- records, only the Administrator (plus ERPNext's built-in Guest) as users, first site's counts unchanged.
NOT yet proven: several sites in ONE stack, the live server, and the branding app on a new site (see "Not checked").
**Never run these scripts against the live site without the lead's and the user's explicit OK, one phase at a time (docs/multi-tenant-plan.md).**

## 1. Settings (shell variables; real shop details only in the untracked `.env`)
| Variable | Meaning | Example |
|---|---|---|
| `ERP_BASE` | address of the new site's server | `http://127.0.0.1:8081` |
| `ERP_HOST` | only when ONE server holds several sites: the site's folder name (sent as the Host header) | `nexa.erp.example` |
| `TENANT_COMPANY` / `TENANT_ABBR` | company name and its short code | `Nexa Pharmacy` / `NP` |
| `TENANT_PREFIX` | start of every setup record's name; empty for a real shop | `""` |
| `TENANT_DEMO` | `0` = no test users, no TEST- customers or items, no fake DDA/PAN/phone | `0` |
| `SELLING_MANIFEST`, `PURCHASING_MANIFEST` | undo lists for THIS site (see step 3); without them the scripts write into the tracked files of the test site | a path outside the repo |
In `.env` (untracked, never in a file that is committed): `ERP_ADMIN_PASSWORD` (must equal the new site's Administrator password), and when known
`SHOP_NAME`, `SHOP_ADDRESS` ("Line one, Line two, City"), `SHOP_DDA`, `SHOP_PAN`, `SHOP_PHONE`. Unset values are skipped, nothing is invented.
No settings = today's test site (Test Pharmacy, TP, TEST- names).

## 2. Make the empty site
Create a site with ERPNext installed and the scheduler on (see `create-site` in `docker-compose.yml`: `bench new-site ... --install-app erpnext`, then `bench --site <site> enable-scheduler`).
Tested form: a separate compose project (own name, own database) whose one site is called `frontend`, published on its own port.

## 3. Per-site undo lists (once per site, files outside the repo)
```
mkdir -p ~/tenant-manifests
echo '{"created": [], "restore": [], "reset_perms": []}' > ~/tenant-manifests/nexa-selling.json
cp ~/tenant-manifests/nexa-selling.json ~/tenant-manifests/nexa-purchasing.json
export SELLING_MANIFEST=~/tenant-manifests/nexa-selling.json PURCHASING_MANIFEST=~/tenant-manifests/nexa-purchasing.json
```
The undo scripts read the same two variables (`undo_selling.py`, `undo_purchasing.py`).

## 4. Build the shop, in THIS order
```
export ERP_BASE=http://127.0.0.1:8081 TENANT_COMPANY="Nexa Pharmacy" TENANT_ABBR=NP TENANT_PREFIX="" TENANT_DEMO=0
python3 -I scripts/setup_company.py      # ERPNext's own setup wizard (Nepal, NPR, VAT 13%), Bank account, POS Profile Counter-1, address from SHOP_ADDRESS
python3 -I scripts/setup_purchasing.py   # BEFORE selling: the units step in selling needs the purchasing custom fields
python3 -I scripts/setup_selling.py      # selling, units, bill, branding
```
All three can be re-run; a second run changes nothing. The wizard took about 33 seconds.

Running it from a one-off container (not from a checkout): mount BOTH `scripts/` and `assets/` (branding reads `assets/logo-main.png`), run it as `--user root` if the host files are root-only, and start Python for frappe from the `sites` folder (`-w /home/frappe/frappe-bench/sites`, `sites_path="."`), as bench does; from the bench folder frappe fails to open `../logs`. This bench has no `get-config`: read `sites/<site>/site_config.json`.

## 5. Check
Counts must satisfy: rows listed == count of the table, never an anchored grep on console output. Expect: 1 company, 1 POS Profile, Customer Walk-in only,
0 items, 0 records whose name starts with TEST, users = Administrator + Guest. Also compare the FIRST site's counts before and after (they must not move).

## Address aliases (the old address stays working)
The web container normally forces one site (`FRAPPE_SITE_NAME_HEADER: frontend`). Without that header the site is chosen by the address typed. Tested locally
(throwaway copy of the compose file only): with the header removed, the site folder name opens the site, any other address gives 404, and adding a link makes an
alias work: `ln -s frontend sites/<alias-address>` inside the sites volume (e.g. `pharma-inventory.zunkireelabs.com`). Login through the alias worked.
The link lives in the volume; the pipeline must create it (not done).

## Sign-in page box (business name + Change)
Add the site to `branding_app/zunkiree_pharma/zunkiree_pharma/tenant_settings.json` with `business_name` (the word typed on the start page) and
`start_page_url` (`https://erp.zunkireelabs.com`). The next deploy switches it on. A listed site that does not exist stops the deploy, so create the site first.

To switch it off, set `"business_name": ""` and merge. Removing the site from the list does not remove the box.

## Two one-line edits per business (address and start page)
1. In `docker-compose.yml`, add the address to the rule of BOTH frontend routers (`pharma-erp-prod`, `pharma-erp-prod-http`), Traefik v2 form: `Host(`pharma-inventory.zunkireelabs.com`) || Host(`<name>.erp.zunkireelabs.com`)`. The site folder name must be exactly that address. Let's Encrypt (HTTP-01) issues the certificate by itself when the new router appears, about a minute after the web container restarts (limit 50 per week per domain; no wildcard certificate).
2. In `start_page/businesses.json`, add `"<name>": "https://<name>.erp.zunkireelabs.com"`.
Both go in with the PR that creates the business. Details: `docs/deploy.md`, "Addresses and certificates".

## Not checked
Several sites in one stack; Traefik passing the Host header; sockets and cookies through an alias; the branding app on a new site (the throwaway had it in the
image but not installed on the site); the shop-address step with a real SHOP_ADDRESS; the live server; memory use of many sites; `deploy.yml` for several sites.
