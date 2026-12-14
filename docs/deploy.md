# Deploying Zunkiree Pharma (pharma-inventory.zunkireelabs.com)

Plain words. **A merge to `main` updates the live shop.** The pipeline is the team's (CI/CD master guide): `.github/workflows/ci.yml`, `deploy.yml`, `rollback.yml`, `docker-compose.yml`. This page says what our feature branch **adds** to it, why, and what to do the first time.

## What our branch changes in the team's pipeline (for a fast review)
| File | Change | Why |
|---|---|---|
| `docker-compose.yml` (`create-site`) | after `new-site`: `bench --site frontend enable-scheduler` | A new ERPNext site starts with the scheduler **off** (no background jobs). Found by testing a throwaway copy. |
| `.github/workflows/deploy.yml` | after `migrate`: `bench --site frontend enable-scheduler` | The live site was created before that line existed. The command is safe to repeat. |
| `docker-compose.yml` (`frontend`) | `FRAPPE_SITE_NAME_HEADER: frontend` removed | The site is now chosen by the address (Host header), so several businesses can share the stack. |
| `docker-compose.yml` (`frontend` health check) | sends `Host: frontend` | Without the header the check would ask for site `127.0.0.1` and get 404 (the deploy waits for "healthy"). |
| `docker-compose.yml` (`create-site`) | `ln -sfn frontend sites/pharma-inventory.zunkireelabs.com` | The old address stays an alias of site `frontend` (a symlink is not a site for bench: no double migrate, no double scheduler). Safe to repeat. |
| `docker-compose.yml` (Traefik rules of the web service) | unchanged | Each business adds one `Host(...)` per router, see "Addresses and certificates". |
| `docker-compose.yml` (`start-page`, new) | nginx serves `start_page/` at `erp.zunkireelabs.com` | The organization-name start page. |
| `.github/workflows/deploy.yml` + new `scripts/deploy_sites.sh` | the per-site steps (install branding app if missing, `host_name`, `migrate`, `enable-scheduler`, `clear-cache`) moved into the script and run for EVERY site | A new business needs no workflow edit. |

Everything else already in the team's pipeline is kept as is and was **tested** (below): the backup before every deploy, the 15 GB disk guard, one image build from `frappe_docker/Dockerfile.pharma` (context `branding_app/`), the patched POS screen mount, waiting for `create-site`, installing `zunkiree_pharma` if it is missing, `host_name`, `migrate`, `clear-cache`, the memory limits.
The branch also adds the **app and configuration code** itself (branding app, setup scripts, tests, docs) and the new logo (`assets/logo-main.png`, also baked into `branding_app/.../public/images/`).

## First deploy of our code on the live site (the site already exists, ERPNext only)
Nothing to do by hand. When the PR is merged, `deploy.yml`:
1. backs up the live (empty) site first (`bench backup --with-files`, kept in the `sites` volume);
2. builds the image (about 1.6 GB on top of the ERPNext base that is already on the server);
3. `docker compose up -d`: the new image replaces the old containers; the database and files are in volumes and are not touched;
4. `create-site` sees that the site exists and skips creation;
5. **`zunkiree_pharma` is not installed yet on the live site** (the site was created with ERPNext only) → the existing step `bench --site frontend install-app zunkiree_pharma` runs once (it is skipped on every later deploy);
6. `set-config host_name https://<domain>`, `migrate`, `enable-scheduler`, `clear-cache`;
7. waits for the web container to be healthy, then the "Verify Health" step checks `https://<domain>/api/method/ping`.

After this the live site has our **code** (branding app, POS patch), but still an **empty database**: no shop settings, no medicines. How to bring the data over: `docs/data-copy.md` (a separate step that needs the user's explicit OK).

**Trap (also in HANDOFF.md):** after any change to the app's `hooks.py`, the site keeps the old hooks in its cache across restarts. `clear-cache` runs in every deploy, which covers it.

## Many businesses on one stack (DRAFT, not deployed)
- **Sites:** each business is a folder `sites/<address>` (e.g. `sites/nexa.erp.zunkireelabs.com`), made once by hand with the recipe in `docs/add-a-business.md`. The folder name IS the address; nginx picks the site from the Host header. An address with no folder gets **404 "does not exist"**.
- **Every deploy** runs `scripts/deploy_sites.sh` inside `backend`. It takes bench's own site list (`frappe.utils.get_sites`: folders with a `site_config.json`, symlinks skipped) and for each site: installs `zunkiree_pharma` if missing, sets `host_name` (`https://$PROD_DOMAIN` for `frontend`, `https://<folder name>` for the others), `migrate`, `enable-scheduler`, `clear-cache`. A failing site stops the deploy (`set -e`): the sites after it are not updated, and the deploy shows red.
- **Branding app on every site:** the script installs `zunkiree_pharma` on every site it finds. Per-business logo/name is not decided yet.
- A deploy updates all businesses at once; a bad update hits all (see Roll back).

### Addresses and certificates: the decided plan (per business, NO wildcard certificate)
Decided by the user on 2026-12-14. Facts from infra-ops (read-only look at the server, no secrets): the shared Traefik is **v2.11** (61 routers from other projects), one resolver `letsencrypt` with **HTTP-01 only**, entrypoints `web` :80 (redirects to `websecure`) and `websecure` :443, Docker network `hosting`, ports 80/443 open, about 2.2 GB RAM available. DNS is done: `erp.zunkireelabs.com` and `*.erp.zunkireelabs.com` point at the server. **We do not touch the shared Traefik.**
- **Start page:** the `start-page` service in `docker-compose.yml` (nginx, `start_page/` read-only, 32 MB) answers `erp.zunkireelabs.com` with its own routers `pharma-erp-start` / `pharma-erp-start-http`. The deploy runs `docker compose up -d --remove-orphans` (all services, none named), so it comes up with the next deploy; no workflow change. The folder is public, including `README.md` and `lookup.test.js`: nothing secret goes in `start_page/`.
- **Each new business = two one-line edits** (see `docs/add-a-business.md`): (1) add `|| Host(`<name>.erp.zunkireelabs.com`)` to the rule of BOTH frontend routers (`pharma-erp-prod` and `pharma-erp-prod-http`), Traefik v2 form, e.g. `"traefik.http.routers.pharma-erp-prod.rule=Host(`pharma-inventory.zunkireelabs.com`) || Host(`nexa.erp.zunkireelabs.com`)"`; (2) add the name to `start_page/businesses.json`. Let's Encrypt HTTP-01 issues that business's certificate by itself, about a minute after the web container starts with the new rule (Traefik asks when the router appears, not on the first visit); the wildcard DNS record is already there.
- **Rate limit:** Let's Encrypt allows 50 new certificates per week per registered domain (`zunkireelabs.com`); 35 exist today. Add businesses one by one, not in bulk.
- **Wildcard later (optional):** needs DNS-01 on the shared Traefik, which needs the user's OK in the Infrastructure Operator terminal. Not planned.
- **Memory:** every extra site adds database and cache use; about 2.2 GB RAM is free on the server, check before the first extra business.
- **Nexa's Host entry** is NOT in this PR; it goes in with the Nexa site creation.

### Backups for many sites (backups are still OFF; this is only how it would look)
Today's pre-deploy backup and the nightly proposal below cover site `frontend` only. For all sites, the same loop as `deploy_sites.sh`: `for s in $(env/bin/python -c "import frappe.utils as u; print(*u.get_sites('sites'))"); do bench --site "$s" backup --with-files; done` (inside `backend`, folder `sites/<s>/private/backups`). The restore recipe below works per site by replacing `frontend` with the folder name. Switching backups on remains the user's decision.

### Switching the live site to this change (what happens at the moment of the deploy)
Measured on a throwaway that started from the OLD compose (only `frontend`, no alias link, header `frontend`) and then ran the NEW one, polling `pharma-inventory.zunkireelabs.com` every 0.1 s: 200, then **about 7 to 9 seconds of "connection refused" while the web container is replaced** (this happens on every deploy, also before this change), then 200 again. **No 404 was seen**: `create-site` made the alias link before the new web container answered. That order is a race, not a guarantee. A proposed small, optional fix: before `docker compose up -d`, run `docker compose exec -T backend ln -sfn frontend sites/pharma-inventory.zunkireelabs.com` in `deploy.yml` (the old backend is still running then); measured the same: 200, ~9 s refused, 200, no 404, but with the link in place before the swap, in every order. ADDED (guarded: only when the backend runs and `sites/frontend` exists, else skipped): `deploy.yml` makes the link before `up -d`.
Realtime (socket.io): the browser connects to the namespace `/<site name>` where the name is the address it was opened at; the server accepts it when the name matches the Host header. Checked by hand with curl on the throwaway: the polling handshake answers 200 for every host (also for an unknown one: it names no site); the namespace step is accepted for the alias and for `nexa` with their own address and refused with "Invalid namespace" for a different name. The next step (the server calls back the public address to check the login) cannot work in the throwaway. **Not checked in a real browser**; test realtime (e.g. POS or a notification) on the alias after the first deploy.

## Roll back
Code and image only. Data is not rolled back.
1. GitHub → **Actions** → **Rollback** → **Run workflow** (the team's workflow): the full commit id of the last good commit and a reason.
2. For a bad *data* change, restore the backup (next section).

## Restore a database backup
Tested on a throwaway copy of this stack. On the server, in the project folder (`docker compose` reads the passwords from the `.env` the deploy wrote):
```
docker compose exec -T backend bench --site frontend backup --with-files                 # a restore replaces the database: back up first
docker compose exec -T backend ls sites/frontend/private/backups                         # newest is last
docker compose exec -T backend bench --site frontend restore sites/frontend/private/backups/<TIME>-frontend-database.sql.gz \
    --db-root-password "$(grep ^PROD_DB_ROOT_PASSWORD .env | cut -d= -f2)" --force
docker compose exec -T backend bench --site frontend clear-cache
```
Files come back with `--with-public-files <...-files.tar> --with-private-files <...-private-files.tar>` on the same command.

## Backup beyond this server: PROPOSAL (not enabled)
A pharmacy ledger must not live on one disk. Proposal for the team to approve: a nightly `bench --site frontend backup --with-files` plus a delete of files older than 14 days (the command does not delete old files), then an **encrypted** copy of the newest 4 files to **another machine** (another server or object storage), 14 daily + 12 monthly copies, and a monthly test restore on a throwaway stack. Needs a decision on the target and on who keeps the encryption key.

## What was tested, and what was not
| Checked (throwaway copy of the team's compose: own project name, no host port, own volumes, all removed afterwards; the local stack was never touched) | Result |
|---|---|
| `docker compose -f docker-compose.yml config -q` | exit 0 |
| `actionlint` (official Docker image) on all workflows | exit 0 |
| The team's CI step `python -m compileall -q scripts branding_app` on Python 3.12 | exit 0 |
| Site created as the compose does it (ERPNext only), then the deploy script's own steps | `zunkiree_pharma` installed (`list-apps`: frappe 16.61.0, erpnext 16.61.0, zunkiree_pharma 0.1.0), `/api/method/ping` = `pong`, Administrator login works |
| A second deploy | no container recreated, "already installed: skipped", patched POS file still served |
| Scheduler | enabled by the new line |
| `migrate`, `clear-cache`, `bench backup --with-files`, `bench restore` | all work (data made after the backup was gone after the restore) |
| **Many sites (throwaway copy of `docker-compose.yml`, project `pharma-erp-tmp5`, removed afterwards):** `docker compose config`, `actionlint` on `deploy.yml` and `rollback.yml` | exit 0 / exit 0 |
| Web container health check | `healthy` in the throwaway |
| Old compose then new compose, polling the alias | see "Switching the live site" above |
| Same, two sites (`frontend`, `nexa.erp.zunkireelabs.com`), `scripts/deploy_sites.sh` run twice | both migrated, `zunkiree_pharma` installed on both, `host_name` right on both, scheduler on for both; the alias was **not** listed as a site; second run rc 0 |
| Same, by address through the web container (Host header) | `frontend`, `nexa.erp...` and `pharma-inventory...` answer 200; a marker note made on each site shows only on its own address, and the old address shows `frontend`'s note; unknown `other.erp...` = 404 "does not exist"; static files 200 on both sites |
| Counts of 27 doctypes on `frontend` before/after, and on the real local stack before/after | identical / identical |
| Start page service (throwaway, project `pharma-erp-tmp7` + a throwaway `traefik:v2.11`, no TLS certificate, fake CA address, removed afterwards) | `index.html`, `businesses.json`, `lookup.js` 200; read-only filesystem works; Traefik lists both routers `enabled`; `Host: erp.zunkireelabs.com` on websecure 200 (start page), on web 302 to https; unknown host 404 |
| **Not verified from here** | the GitHub Actions run itself, SSH, the real shared Traefik (its 60 other routers, name clashes were avoided by the `pharma-erp-start` prefix, not checked on the server), the real Let's Encrypt issue, cookies/websocket through a second address, the `hosting` network, server memory/disk/build time, the `rollback.yml` run (unchanged; it backs up `frontend` only) |
