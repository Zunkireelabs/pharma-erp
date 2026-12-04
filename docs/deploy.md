# Deploying Zunkiree Pharma (pharma-inventory.zunkireelabs.com)

Plain words. **A merge to `main` updates the live shop.** The pipeline is the team's (CI/CD master guide): `.github/workflows/ci.yml`, `deploy.yml`, `rollback.yml`, `docker-compose.yml`. This page says what our feature branch **adds** to it, why, and what to do the first time.

## What our branch changes in the team's pipeline (4 lines, for a fast review)
| File | Change | Why |
|---|---|---|
| `docker-compose.yml` (`create-site`) | after `new-site`: `bench --site frontend enable-scheduler` | A new ERPNext site starts with the scheduler **off** (no background jobs). Found by testing a throwaway copy. |
| `.github/workflows/deploy.yml` | after `migrate`: `bench --site frontend enable-scheduler` | The live site was created before that line existed. The command is safe to repeat. |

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
| **Not verified from here** | the GitHub Actions run itself, SSH, Traefik routing and certificate, the `hosting` network, server memory/disk/build time |
