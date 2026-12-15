# Plan: create Nexa Pharmacy on live (for the user to review)

**Documents only. Nothing here has been run on live.** Every step on the server is `needs-verification` until it has been rehearsed on a throwaway copy and then run once. Nothing happens without the user's OK (steps marked "user OK").

## 1. What is created, and what is not
| Created on live for Nexa | NOT created |
|---|---|
| New site `nexa.erp.zunkireelabs.com` (own database, same containers) | Nothing inside the site `frontend` (pharma-inventory) changes |
| Company **Nexa Pharmacy**, short code **NP**, currency NPR, Nepal VAT 13%, standard chart of accounts | No test data: no TEST- names, no test customers, items or users |
| Pharmacy setup: batch/expiry, units (Strip/Box), purchase and selling settings, bill format, POS Profile `Counter-1`, bank account | No colleague accounts (see open decisions) |
| Users: **Administrator only** (plus ERPNext's built-in Guest) | No real shop details until the user gives them (see 3) |
| Branding app `zunkiree_pharma` (Zunkiree ERP name and logo) | No backups switched on (see 8) |
Proven locally on a throwaway on 2026-12-13/14: 0 TEST- records, users = Administrator + Guest, first site's counts unchanged (`docs/add-a-business.md`).

## 2. How it runs on the server: two options
The setup scripts only talk HTTP to the site, so on the server they run **inside the Docker network**: address `http://frontend:8080` (the web container) with the site name sent as the Host header (`ERP_BASE=http://frontend:8080`, `ERP_HOST=nexa.erp.zunkireelabs.com`). The scripts are plain Python without extra packages. They are not inside the image, so a one-off container gets them mounted read-only. `needs-verification` (the exact command, memory of the one-off container).

One-off command, same for both options (run in the project folder on the server, where `git pull` already brought `scripts/`):
```
docker compose run --rm --no-deps \
  -v "$PWD/scripts:/app/scripts:ro" \
  -v "$PWD/assets:/app/assets:ro" \
  -v "$HOME/tenant/nexa/shop.env:/app/.env:ro" \
  -v "$HOME/tenant/nexa/manifests:/manifests" \
  -e ERP_BASE=http://frontend:8080 -e ERP_HOST=nexa.erp.zunkireelabs.com \
  -e TENANT_COMPANY="Nexa Pharmacy" -e TENANT_ABBR=NP -e TENANT_PREFIX="" -e TENANT_DEMO=0 \
  -e SELLING_MANIFEST=/manifests/selling.json -e PURCHASING_MANIFEST=/manifests/purchasing.json \
  -e ERP_ADMIN_PASSWORD \
  backend python3 -I /app/scripts/setup_company.py     # then setup_purchasing.py, then setup_selling.py (this order)
```
Why this shape: `assets` is mounted too, because `setup_selling` (branding) reads the logo `assets/logo-main.png` (found on the live run, 2026-12-15). The scripts read secrets from the environment first, otherwise from a `.env` next to the `scripts` folder (`/app/.env` here). The server's own `.env` (database and admin passwords of `frontend`) is **not** mounted, so the Nexa run cannot see it. The undo lists (manifests) live outside the repo in `~/tenant/nexa/manifests`, one pair per business.

| | (a) Someone runs the commands over SSH | (b) A manually started GitHub workflow |
|---|---|---|
| Who | infra-ops or the user, at a server terminal | the user (or the executor via the PR) presses "Run workflow"; it needs the same approval as production (`environment: production`) |
| Secrets | typed into the terminal (shell history, screen) | GitHub secret, never typed or shown |
| Record | none except what is pasted back | a run log in GitHub for every business |
| Repeat for business 3, 4, ... | the same hand work every time, easy to slip | same button, new name (checked: lowercase letters, digits, dash only) |
| Cost | none to prepare | one new workflow file to write and review (Hardik owns the pipeline), rehearsal on a throwaway first |
| Risk | typing errors on a live server | a bug in the workflow acts on live; limited by the approval gate and by inputs that can only create, never drop |
**Recommendation: (b).** It leaves a log, keeps the password out of terminals, and business 3 costs nothing extra. Rehearse the same script on a throwaway stack first, then run it once with the user watching. (a) is the fallback if the workflow is not ready: same commands, done by infra-ops.

Workflow inputs (draft): `site` (e.g. `nexa`, becomes `nexa.erp.zunkireelabs.com`), `company` (Nexa Pharmacy), `abbr` (NP). It runs, in order: create site (`bench new-site ... --install-app erpnext`, `enable-scheduler`, as `create-site` in `docker-compose.yml`) → `scripts/deploy_sites.sh` (installs the branding app and updates every site) → the three setup scripts above.

## 3. Secrets and per-tenant values
| What | Where it lives | How it reaches the new site |
|---|---|---|
| Nexa admin password | **new GitHub secret `NEXA_ERP_ADMIN_PASSWORD`** (environment `production`); chosen by the user, long and random | the workflow passes it to the server step as an environment variable; it sets the site's Administrator password at creation and is given to the setup scripts as `ERP_ADMIN_PASSWORD`. Never written to a file or to the repo. (Option a: typed once with `read -s`.) |
| Database root password | already on the server (`PROD_DB_ROOT_PASSWORD` in the project's `.env`) | used by `bench new-site` as today |
| Shop details `SHOP_NAME`, `SHOP_ADDRESS`, `SHOP_DDA`, `SHOP_PAN`, `SHOP_PHONE` | **a per-business file on the server, outside the repo**: `~/tenant/nexa/shop.env`, owner-only (mode 600), written once by infra-ops from values the user gives | mounted as `/app/.env` in the one-off container (command above). One file per business, so Nexa's details never mix with another shop's. Today all five live in ONE `.env` (see `.env.example`), which is why this is needed. |
Smallest change: **no code change at all**: the scripts already read the environment first and `.env` next to the scripts second. Unset details are skipped, nothing is invented (the bill prints without them). The path for the real address in `setup_company.py` (`SHOP_ADDRESS`) was never run with a real value: `needs-verification`.
The server never needs the user's personal email: the setup wizard is run without an email (Administrator stays the only user).
No real value appears in this repo, ever.

## 4. The address: two one-line edits, one certificate
1. `docker-compose.yml`: add `|| Host(`nexa.erp.zunkireelabs.com`)` to the rule of **both** frontend routers (`pharma-erp-prod` and `pharma-erp-prod-http`), Traefik v2 form:
   `"traefik.http.routers.pharma-erp-prod.rule=Host(`pharma-inventory.zunkireelabs.com`) || Host(`nexa.erp.zunkireelabs.com`)"` (same text for `...pharma-erp-prod-http.rule`). Details: `docs/deploy.md`.
2. `start_page/businesses.json`: the entry `"nexa"` is **already there**; typing "nexa" on `erp.zunkireelabs.com` already forwards to the Nexa address (which shows "does not exist" until the site is created).
**Certificate:** Let's Encrypt (HTTP-01) is asked when the router *appears*, not at the first visit: about a minute after the web container starts with the new rule. (The older text "at the first visit" was wrong and is corrected in `docs/deploy.md`.) Limit: 50 new certificates per week per registered domain; 35 exist today.
**Side effect to expect:** a changed label recreates the web container, so `pharma-inventory.zunkireelabs.com` is refused for about 7 to 9 seconds during that deploy (as measured for the earlier change). `needs-verification` on live.
Merge the router PR **just before** the site creation, so the certificate is ready when the site appears.

## 5. Order of steps, who does them, and the check after each
| # | Step | Who | Check afterwards |
|---|---|---|---|
| 0 | Decisions in section 8; user OK for this plan | user | written OK |
| 1 | Make the secret `NEXA_ERP_ADMIN_PASSWORD`; give the shop details (or say "later") | user | secret exists (name only is visible) |
| 2 | Create `~/tenant/nexa/shop.env` (600) and `~/tenant/nexa/manifests/` on the server | infra-ops | file exists, owner-only, not inside the repo folder |
| 3 | Before anything: save the `frontend` counts (27 doctype counts, read only) | infra-ops or executor | file of counts kept |
| 4 | Router PR (section 4) merged, deploy green | user merges | `https://nexa.erp.zunkireelabs.com` shows a valid padlock (certificate issued), page says site does not exist; `pharma-inventory` still works |
| 5 | Run the workflow (or option a): create site, branding, company, purchasing, selling | executor / user presses the button | log shows each script ends; re-running changes nothing |
| 6 | Check Nexa: 1 company, 1 POS Profile, Walk-in customer only, 0 items, **0 records named TEST-**, users = Administrator + Guest | executor | counts per `docs/add-a-business.md` section 5 |
| 7 | Check `frontend` counts again | infra-ops or executor | identical to step 3 |
| 8 | Open the address in a browser; type "nexa" on the start page | user | login page with padlock; start page forwards |
| 9 | Test realtime (a notification or the POS screen) on `pharma-inventory` and on Nexa | user | works on both (never proven in a real browser: `needs-verification`) |
| 10 | Log in as Administrator, change nothing else yet | user | login works |

## 6. Rollback (frontend is never touched)
| Problem | Action | Needs user OK |
|---|---|---|
| Wrong router rule or certificate trouble | revert the router PR (the web container is recreated, a few seconds refused) | the revert merge |
| Site half-built, wrong names | re-run is safe for the setup scripts; the undo scripts `undo_purchasing.py` / `undo_selling.py` with the same manifests remove only what the scripts created | yes, on live |
| Nexa must go entirely | `bench drop-site nexa.erp.zunkireelabs.com` (inside `backend`): **destructive**, removes the Nexa database; then remove `~/tenant/nexa`; the `"nexa"` line in `businesses.json` and the router rule are reverted by PR | **yes, explicit, every time** |
| Anything touching `frontend` or deleting a volume | not part of this plan | never without the user |
The shared Traefik is not touched in any case. A leftover certificate is harmless.

## 7. Memory (infra-ops numbers)
Server 7.9 GB in total, about 2.2 GB available; the pharma containers use about 640 MB. A new site adds a **database inside the same database container**, not new containers. Every deploy and the one-off setup container add a short peak (the one-off container takes the backend's limit of 768 MB while it runs). `needs-verification`: real memory use with two sites under load; check after step 6.

## 8. Open decisions for the user
| # | Decision | Notes |
|---|---|---|
| 1 | **Backups for Nexa** before it holds real data | Backups are off today (the user's earlier decision). This plan does not change that. Please say when they should be switched on. |
| 2 | **Roles on Nexa**: who gets which role and when | Today only Administrator. Colleague accounts, passwords and roles are a separate step after go-live. |
| 3 | **Real shop details timing** (name, address, DDA, PAN, phone) | Now (in `shop.env` before step 5) or later (scripts are re-runnable; the bill prints without them until then). |
| 4 | Option (a) or (b) for step 5 | Recommendation (b). |
| 5 | Who writes and reviews the workflow | Hardik owns the pipeline. |

## 9. What is not proven (all `needs-verification`)
The one-off `docker compose run` command on the real server; the workflow itself; branding on a new site (the branding app was not installed on the earlier throwaway); `SHOP_ADDRESS` with a real value; memory with two sites; realtime on a second address in a real browser; the label-change restart on live.
