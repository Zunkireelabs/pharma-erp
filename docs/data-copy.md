# Copying the local shop data to the live site (one time)

**Status: prepared, NOT run.** Nothing in this page has been run on the server. It needs (1) the pipeline PR merged and the deploy green, and (2) the user's explicit OK. The whole sequence (steps 3 to 6, with the sanitised files) was run and checked on a throwaway local copy of the same stack (restore, `migrate`, scheduler on, three apps listed, ping = pong, Administrator login with the new password = 200, no test user enabled). Only the **server-side parts** (user, address, folder, disk, Traefik) are unverified.

## What this does, in one paragraph
The live site (https://pharma-inventory.zunkireelabs.com) is an empty ERPNext. The user chose to make it the same as the local test system by restoring a backup of the local database and files into it. The local database contains TEST- records, test users and weak passwords, so the backup was **sanitised first, in a throwaway copy**, and only the sanitised set leaves this computer. (The first sanitising missed one account, `admin@gmail.com`: see "What went wrong" below.)

## Where the files are (on the Mac, outside the repo, never committed)
`~/pharma-erp-backups/2026-12-04-live-copy/`
| File | What |
|---|---|
| `sanitized/*-database.sql.gz`, `*-files.tar`, `*-private-files.tar` | **the three files to upload** |
| `sanitized/*-site_config_backup.json` | **do NOT upload or restore**: it holds the throwaway's own database credentials |
| `raw/` | the UNsanitised local backup (weak passwords): never upload; delete it when the copy is done |
| `ADMIN-PASSWORD.txt` | the new strong Administrator password (mode 600). Move it into a password manager, then delete the file. |

## What was sanitised (done in the throwaway, checked afterwards)
| Item | Before | After (checked) |
|---|---|---|
| Administrator password | the local one, 5 characters | random 24-character value (in `ADMIN-PASSWORD.txt`); login with it = 200, the old one = 401 |
| **admin@gmail.com** (System Manager, 43 roles, the setup-wizard account) | **NOT sanitised: my first check missed it** (see "What went wrong") | its password is **weak**: it matches one of 38 very common guesses. **Must be fixed before or right after the copy** (set a strong password or disable it) |
| 7 test users (test-seller, test-salesonly, test-shopadmin, test-approver, test-accounts, test-staff, test-newstaff) | enabled; 6 of them with the shared test password | **disabled** and each given a random password nobody knows |
| API keys and secrets | none existed | cleared anyway |
| Login sessions and logs (sessions 5388, activity log 5417, access log 113, error log 149) | present | removed |
| Plaintext passwords in the dump | | none: only hashes (checked: the shared test password and the local admin password do not appear in the dump) |

**Left as they are (the user chose a straight copy, option B), please know:**
- **Accounts after the copy (all 13 users of the local site, checked without a filter on 2026-12-05):**
  | Account | State after the copy | Note |
  |---|---|---|
  | `Administrator` | enabled, **new random password** | System Manager |
  | `admin@gmail.com` | enabled, **WEAK password (found 2026-12-05)** | System Manager with 43 roles: **set a strong password or disable it** before/just after the copy; the owner does it in the browser |
  | `staff-account-1`, `staff-account-2` | enabled, **NO password set** | cannot log in until a password is set or reset |
  | `owner-account` | enabled, a local password is set | strength unknown (not in a list of 38 common guesses) |
  | the 7 test users | **disabled**, random passwords | test-seller, test-salesonly, test-shopadmin, test-approver, test-accounts, test-staff, test-newstaff |
  | `Guest` | the ERPNext built-in | not a login |
- **TEST- data stays** (18 items, 3 customers, 1 supplier, 2 doctors, 3 manufacturers, 9 reports, 14 Client Scripts, 3 workflows, 26 batches, 2 POS profiles), plus 30 sales invoices (25 submitted), 35 purchase receipts, 8 purchase invoices, 16 purchase orders, 12 payment entries, 64 stock ledger lines. Submitted documents cannot be deleted later. The company is named **"Test Pharmacy"** (abbreviation TP) and the accounts and warehouses end in "- TP".
- **The shop's real details** (name, address, DDA, PAN, phone) are in the Company record and its Address (printed on the bill), and inside every submitted invoice. That is intended.
- **A local POS shift is still open: `POS-OPE-2026-00006` (dated 2026-12-03).** After the copy the first sale will be refused ("Outdated POS Opening Entry") until someone closes it: Selling → POS Closing Entry → pick it → Submit.
- Everything the local site had stays, including the credit rules, price rules and the Sales User rights on POS sessions.

## What went wrong in the first sanitising check (2026-12-04) and the rule it created
I listed the users with a script and filtered its output with a line that had to **start** with `USER`. The bench console prints its prompt in front of the **first** printed line (`In [2]: ... USER admin@gmail.com`), so that first line was thrown away. `admin@gmail.com` sorts first by name, so it was exactly the account that vanished from my list. I did it twice (the first check and the "final" re-check), and I wrote "no weak passwords" and "no such user". Both statements were wrong. I found it only because the live "enabled users" list showed the account. The wider guess list (38 guesses instead of my first 7) then showed its password is weak.
**Rule from now on, for every inspection or sanitising run:** (1) print a blank line before the first result and search the output **without** an anchor, or print a marker line first; (2) **cross-check the count**: the number of users counted must equal `SELECT COUNT(*) FROM tabUser`, and the check stops with a clear message if it does not; (3) test passwords against a wide list, not only a few. `scripts/data-copy-postcheck.sh` now does (1) and (2) for the live site.

## About passwords and the encryption key (what is required, exactly)
- ERPNext stores two kinds of secrets: user passwords (**hashed**, they do not depend on any key) and other passwords such as email-account or API secrets (**encrypted** with the site's `encryption_key` in `site_config.json`).
- Checked: the local site has **no `encryption_key`** in its site config and its `__Auth` table holds only the 9 hashed user passwords (nothing encrypted). So **nothing has to match**: the live site keeps its own `site_config.json` (do not replace it) and creates its own key the first time it needs one.
- **If that ever changes** (an email account or API secret is saved on the *local* site before the copy), the live site's `encryption_key` must be set to the local one first. Check before copying: `docker exec pharma-erp-backend-1 bench --site frontend mariadb -e "SELECT COUNT(*) FROM __Auth WHERE encrypted=1"` must print 0.
- The `--encryption-key` option of `bench restore` is for *encrypted backup files*, not this key; ours are not encrypted.

## Assumptions checked
| Assumption | Result |
|---|---|
| Site name is `frontend` on both | yes (local, throwaway and the team's compose) |
| Same app versions | local, throwaway and the image the deploy builds: frappe 16.61.0, erpnext 16.61.0, zunkiree_pharma 0.1.0 (all built from `frappe_docker/Dockerfile.pharma`) |
| The restore comes **after** the image with our branding app is live | required: step 0 checks it |
| Restore works into a site created the way the team's compose creates it | yes (throwaway: "Site frontend has been restored with files", `migrate` ran, ping = pong, `list-apps` shows the three apps) |

## The steps (in this order). Server folder: `/home/zunkireelabs/devprojects/webapps/pharma-erp-prod`

**Before: the user says OK, the PR is merged, the deploy is green.**

### 0. Check the live site is ready
```
cd /home/zunkireelabs/devprojects/webapps/pharma-erp-prod
docker compose exec -T backend bench --site frontend list-apps      # must list frappe, erpnext 16.61.0 and zunkiree_pharma
curl -s https://pharma-inventory.zunkireelabs.com/api/method/ping   # {"message":"pong"}
```
If `zunkiree_pharma` is missing, stop: the deploy has not run our code yet.

### 1. Safety copy of the live (empty) site: this is the rollback
```
docker compose exec -T backend bench --site frontend backup --with-files
docker compose exec -T backend ls -t sites/frontend/private/backups | head -4      # write down the TIME prefix of the newest set
```
Keep these files. (The deploy also makes one before every deploy.)

### 2. Upload the three sanitised files (from the Mac)
```
ssh <deploy-user>@<server> mkdir -p ~/pharma-restore
scp ~/pharma-erp-backups/2026-12-04-live-copy/sanitized/*-database.sql.gz \
    ~/pharma-erp-backups/2026-12-04-live-copy/sanitized/*-files.tar \
    ~/pharma-erp-backups/2026-12-04-live-copy/sanitized/*-private-files.tar \
    <deploy-user>@<server>:~/pharma-restore/
```
(`<deploy-user>` and `<server>`: the user and address the team already uses for the deploy; not written here.) Do not upload the `site_config_backup.json` or anything from `raw/`.

### 3. Put them into the backend container and pause the background workers
```
cd /home/zunkireelabs/devprojects/webapps/pharma-erp-prod
docker compose cp ~/pharma-restore/. backend:/tmp/restore/
docker compose exec -T -u root backend sh -c 'chown -R frappe /tmp/restore && chmod 640 /tmp/restore/*'
docker compose stop scheduler queue-short queue-long
```
The `chown` line is needed: files copied in keep the private mode they had on the server, and without it the restore stops with `PermissionError: [Errno 13]` (found and fixed while testing these exact commands on the throwaway).

### 4. Restore (this REPLACES the live database; step 1 is the way back)
```
P=<the TIME prefix of the uploaded files, e.g. 20261204_172202-frontend>
DBP=$(grep ^PROD_DB_ROOT_PASSWORD .env | cut -d= -f2)
docker compose exec -T backend bench --site frontend restore /tmp/restore/$P-database.sql.gz \
    --db-root-password "$DBP" \
    --with-public-files /tmp/restore/$P-files.tar \
    --with-private-files /tmp/restore/$P-private-files.tar --force
```

### 5. Bring it up to date and switch everything back on
```
docker compose exec -T backend bench --site frontend set-config host_name "https://pharma-inventory.zunkireelabs.com"
docker compose exec -T backend bench --site frontend migrate
docker compose exec -T backend bench --site frontend enable-scheduler
docker compose exec -T backend bench --site frontend clear-cache
docker compose start scheduler queue-short queue-long
```

### 6. Check
```
curl -s https://pharma-inventory.zunkireelabs.com/api/method/ping                         # pong
docker compose exec -T backend bench --site frontend list-apps                            # three apps
```
Then in the browser: log in as **Administrator** with the password from `ADMIN-PASSWORD.txt` (the old local password must NOT work), check the logo and the bill preview, close the old POS shift `POS-OPE-2026-00006`, and confirm the 7 test users are disabled (Setup → Users).

### 7. Clean up
Delete `~/pharma-restore` on the server (`rm -r ~/pharma-restore`: look at the path first). On the Mac: move `ADMIN-PASSWORD.txt` into the password manager and delete it, and delete `raw/`.
**GitHub secret note:** the running site's Administrator password is now the one from the file. The secret `PROD_ERP_ADMIN_PASSWORD` is only read when a site is created, so it no longer matches; update it to the same value if you want the two to agree (nothing breaks if you do not).

## Roll back (the copy went wrong)
Restore the safety backup from step 1 with the same command as step 4, using the TIME prefix written down in step 1 and the files already in `sites/frontend/private/backups` (no upload needed):
```
docker compose exec -T backend bench --site frontend restore sites/frontend/private/backups/<TIME>-frontend-database.sql.gz --db-root-password "$DBP" --force
docker compose exec -T backend bench --site frontend clear-cache
```
Then run step 5's last line again if the workers were stopped. This returns the live site to the empty site it was.

## Not verified
Every command **on the server** (the user and address, the container-copy and restore syntax on that host, disk space, Traefik/health after the restore). The restore itself and the sanitising were run on a throwaway local stack built from the same compose file.
