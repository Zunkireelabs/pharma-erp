# Hand-over: put the sanitised shop data on the live site (one page)

For the person who runs it on the server (Hardik / infra). Plain words. Full background: `docs/data-copy.md`.

## What this is
The live site `https://pharma-inventory.zunkireelabs.com` is an **empty** ERPNext. We want it to hold the same data as the local test system (settings, medicines, bills layout, test records). The steps **replace the live database** with a **sanitised copy** of the local one (Administrator has a new strong password, the 7 test users are disabled, API keys and logs are removed).
**Accounts that come over (checked on 2026-12-05):** `Administrator` (new strong password); **`admin@gmail.com` (System Manager, 43 roles) with a WEAK password: the owner must set a strong password for it or disable it (in the browser), before or right after the copy**; `staff-account-1` and `staff-account-2` (enabled, **no password set**, cannot log in); `owner-account` (enabled, a password is set, strength unknown); the 7 `test-*` users (disabled). Everything else about the accounts is in `docs/data-copy.md` ("What went wrong").
- **Nothing is lost:** the live site is empty. Step 1 makes a **safety backup of it**; that backup is the way back.
- Only touch: the folder `/home/zunkireelabs/devprojects/webapps/pharma-erp-prod`, its containers (`pharma-erp-prod-*`) and `~/pharma-restore`. Nothing else on the server (no other project, no Traefik, no `docker prune`).
- **Never paste a password anywhere** (chat, notes, outputs). The commands below read the database password from the server's own `.env` without printing it.

## Before you start: the three files
Made on 2026-12-04, sanitised. They hold **real shop data**: send them by a private channel only (see "How they get to the server"). **Do NOT send** `*-site_config_backup.json`, the `raw/` folder or `ADMIN-PASSWORD.txt`.

| File | Size (bytes) | sha256 |
|---|---|---|
| `20261204_172202-frontend-database.sql.gz` | 3275143 | `e3852449c874ce3081da4c6f125a0195a04aa6709d220094c6ff71d964d1f9d7` |
| `20261204_172202-frontend-files.tar` | 81920 | `46786673690b4fbffbf960c4598b6b475074bef18c190d2ae677b5ca4fdef872` |
| `20261204_172202-frontend-private-files.tar` | 2713600 | `4557953c61f85cbe8ff2cd5b3839cd3f787102515bb1dda4eb33c903b9f7081c` |

### How they get to the server (either way)
1. **The owner copies them himself** (he has access): from his Mac
   `scp ~/pharma-erp-backups/2026-12-04-live-copy/sanitized/*-database.sql.gz ~/pharma-erp-backups/2026-12-04-live-copy/sanitized/*-files.tar ~/pharma-erp-backups/2026-12-04-live-copy/sanitized/*-private-files.tar <deploy-user>@<server>:~/pharma-restore/`
   (create the folder first: `ssh <deploy-user>@<server> mkdir -p ~/pharma-restore`; use the login that works, the owner's ssh config may use another user).
2. **Or through the team's usual private channel** (a private file share to the server). **No public links, no attachments in shared chat channels.**

On the server, check the upload before anything else:
```
cd ~/pharma-restore && ls -l && sha256sum *
```
The sizes and the three sha256 values must equal the table. If not: stop and ask.

## The steps, in order (server folder: `/home/zunkireelabs/devprojects/webapps/pharma-erp-prod`)
**After each step, send back its output** (passwords hidden). Do the next step only when the previous one looks right.

**Step 0 (checks).** Output to send: both commands.
```
cd /home/zunkireelabs/devprojects/webapps/pharma-erp-prod
docker compose exec -T backend bench --site frontend list-apps      # frappe 16.61.0, erpnext 16.61.0 and zunkiree_pharma must all be there
curl -s https://pharma-inventory.zunkireelabs.com/api/method/ping   # {"message":"pong"}
df -h /home | tail -1                                                # a few GB free is plenty (the files are 6 MB)
```
**Step 1 (safety backup of the EMPTY live site = the rollback).** Output to send: the backup summary and the file list.
```
docker compose exec -T backend bench --site frontend backup --with-files
docker compose exec -T backend ls -lt sites/frontend/private/backups | head -6
```
Write down the TIME prefix of the newest set (like `20261204_...-frontend`). **There must be 4 files with that prefix** (database, files, private-files, config). No step 4 without them.

**Step 2 (upload).** Done by the owner or by the team channel (above). Output to send: the `ls -l` and `sha256sum` check.

**Step 3 (put the files in the container, stop the background workers).** Output to send: the three command results.
```
docker compose cp ~/pharma-restore/. backend:/tmp/restore/
docker compose exec -T -u root backend sh -c 'chown -R frappe /tmp/restore && chmod 640 /tmp/restore/*'
docker compose stop scheduler queue-short queue-long
```
(The `chown` is needed: without it the restore stops with `PermissionError`.)

**Step 4 (the restore: this REPLACES the live database).** Output to send: the last lines ("Site frontend has been restored with files"). To keep the password out of the shell history type `set +o history` first.
```
P=20261204_172202-frontend
DBP=$(grep ^PROD_DB_ROOT_PASSWORD .env | cut -d= -f2)
docker compose exec -T backend bench --site frontend restore /tmp/restore/$P-database.sql.gz \
    --db-root-password "$DBP" \
    --with-public-files /tmp/restore/$P-files.tar \
    --with-private-files /tmp/restore/$P-private-files.tar --force
unset DBP; set -o history
```
**Step 5 (bring it up to date and switch everything back ON: never skip the last line, even if something above failed).** Output to send: all results.
```
docker compose exec -T backend bench --site frontend set-config host_name "https://pharma-inventory.zunkireelabs.com"
docker compose exec -T backend bench --site frontend migrate
docker compose exec -T backend bench --site frontend enable-scheduler
docker compose exec -T backend bench --site frontend clear-cache
docker compose start scheduler queue-short queue-long
docker compose ps
```
**Step 6 (checks: one block).** Save the script `data-copy-postcheck.sh` (sent with this note; it is read-only and prints no password) into the project folder and run it. **Send back the WHOLE output.**
```
cd /home/zunkireelabs/devprojects/webapps/pharma-erp-prod
bash data-copy-postcheck.sh
```
**Step 7 (clean up, after the owner says the checks are fine).**
```
ls ~/pharma-restore          # look first: only our three files
rm -r ~/pharma-restore
docker compose exec -T -u root backend rm -r /tmp/restore
```
The owner (not you) then sets a strong password for `admin@gmail.com` (or disables it) if that was not done yet, tests the login with the new Administrator password, moves `ADMIN-PASSWORD.txt` into a password manager, deletes `raw/`, updates the GitHub secret `PROD_ERP_ADMIN_PASSWORD` and closes the old POS shift `POS-OPE-2026-00006`. **Do not close that shift.**

## STOP and ask (do not improvise) if
- step 0 does not show all three apps or the ping is not `pong`;
- step 1 gives fewer than 4 files, or any error;
- the upload's sizes or sha256 do not match the table;
- step 4 prints any error, or does not end with "Site frontend has been restored with files";
- step 5 prints an error, `docker compose ps` shows a container not Up (except `configurator` and `create-site`, which exit with 0), or the ping is not `pong`;
- the step 6 output shows something other than its "expect" text, **in particular**: the user list is not complete (its count line says MISMATCH), or an enabled System Manager other than `Administrator` appears (the only allowed extra is `admin@gmail.com`, and only after the owner gave it a new strong password).

## If it goes wrong after step 4: roll back (this returns the live site to the empty site it was)
Use the TIME prefix written down in step 1 (the files are already on the server, no upload):
```
DBP=$(grep ^PROD_DB_ROOT_PASSWORD .env | cut -d= -f2)
docker compose exec -T backend bench --site frontend restore sites/frontend/private/backups/<TIME>-frontend-database.sql.gz --db-root-password "$DBP" --force
unset DBP
docker compose exec -T backend bench --site frontend clear-cache
docker compose start scheduler queue-short queue-long
docker compose ps
```
Then send the output and wait for instructions.
