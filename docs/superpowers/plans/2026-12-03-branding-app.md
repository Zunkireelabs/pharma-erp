# Branding app plan (Tasks 13 to 15), follows the Selling/POS plan

> Executor: superpowers:executing-plans, natively (no subagents, no git, nothing on Plane). Ledger: `notes/05-selling-build.md` (continue the numbering). Runs ONLY after Task 12 of the selling plan is accepted by the lead. The user chose option (c) on 2026-12-03.

**Goal:** Make the product look like the user's own (Zunkiree Pharma): no "ERPNext" or "Frappe" tiles, rail logo or home card visible to shop staff, using a small custom Frappe app, without changing ERPNext's own code.

**Architecture:** A custom app `zunkiree_pharma` (Python package, hooks only; no new doctypes) is baked into a custom Docker image `zunkiree/pharma:v16.61.0-1` built FROM `frappe/erpnext:v16.61.0`. All frappe services in `frappe_docker/pwd.yml` then use that image (via a compose override file, like the POS patch). The app (1) returns only its own entry from the apps-screen function by overriding `frappe.apps.get_apps` (hooks `override_whitelisted_methods`), with the name, logo and route from `scripts/brand.json`; (2) ships the brand logo; (3) includes a small CSS/JS file (`app_include_css`, `app_include_js`) that hides the remaining ERPNext marks (rail logo, "Get to know ERPNext" card) and sets the page title; (4) optionally carries the POS patch (decision in Task 14, only if the mount already works, leave it).

**Facts checked by the lead (2026-12-03):** `frappe.apps.get_apps` and `get_hooks("add_to_apps_screen")` build the apps screen; the dock is a document; backend and frontend containers are the same image; free disk 9.4 GB, the base image is 7.7 GB and shared, so the new layer is small. The Frappe version in the image is 5.31.1 (frappe-bench).

## User decision (2026-12-03, after the plan was written)
The "ERPNext" tile on the apps screen and the blue "E" at the top of the left rail are replaced with a **blue "Z"** logo (tile title "Zunkiree Pharma"). Add `tile_logo` (file `assets/logo-z-blue.svg`: a rounded square in the ERPNext tile blue with a white Z, same size and shape as the current tiles) to `scripts/brand.json`; the app's `get_apps` override and the rail-logo CSS/JS use it. The "+" logo stays on the login page, navbar and favicon until the user says otherwise (lead suggests using the Z everywhere: ask the user later; the change is one value in `brand.json`).

## Global Constraints
- Test data prefix `TEST-`. Never touch `../pharmacy-inventory`. No volume deletes, no `docker system prune`, no `colima delete`.
- ASK THE USER before (a) recreating any container with the new image and (b) installing the app on the site. A backup of the site goes first (`bench backup --with-files`, copy to `~/pharma-erp-backups/<date>-before-branding-app/`).
- Rollback must be one command: switch compose back to the original image (drop the override) and `bench --site frontend uninstall-app zunkiree_pharma`. Test it on a copy of the compose files before the real switch.
- The app must not change data or screens except branding. No Server Scripts. Brand values only from `scripts/brand.json`.
- Disk check before and after the image build; stop under 3 GB free.

## Task 13: Build the app and the image (no site change yet)
**Files:** Create `branding_app/zunkiree_pharma/` (`pyproject.toml`, `zunkiree_pharma/__init__.py`, `hooks.py`, `api.py`, `public/images/logo.svg`, `public/css/brand.css`, `public/js/brand.js`), `frappe_docker/Dockerfile.pharma`, `frappe_docker/branding-app.override.yml`, `scripts/build_branding_image.py`.
- [ ] Test first (`verify_selling.py`, new tests, read-only until the switch): `test_branding_image_built` (image exists, `bench` inside lists the app), `test_branding_override_file_valid` (`docker compose config` with pwd.yml + both overrides succeeds and every frappe service uses the new image), `test_get_apps_filter` (a Python unit test of `api.get_apps` with a faked hook list returns only our entry with name, logo, route; no other app).
- [ ] Write the app and Dockerfile (`FROM frappe/erpnext:v16.61.0`, copy the app, `pip install`, `bench build --app zunkiree_pharma`, no site access at build time). Build the image. Record image size and disk.
- [ ] STOP: report to the lead; the lead asks the user for the go-ahead to switch.

## Task 14: Switch and install (needs the user's OK)
- [ ] Backup (above). Recreate backend, frontend, scheduler, queue workers and websocket with the override (data containers untouched); `bench --site frontend install-app zunkiree_pharma`; `bench --site frontend migrate`; clear cache.
- [ ] Confirm the POS patch mount still works (marker v2 served, verify_selling patch tests) and the queue workers are running.
- [ ] Browser checks (agent-browser; closed): apps screen shows only "Zunkiree Pharma" with the "+" logo, rail logo is ours, no "ERPNext"/"Framework" text on the home page and 10 main screens; login page and tab title unchanged; POS, a bill print, a credit sale, and a purchase receipt still work.
- [ ] Tests: `test_apps_screen_only_ours` (calls `frappe.apps.get_apps` as Administrator and as test-shopadmin), `test_brand_values_from_file`.
- [ ] Full suites green (selling and purchasing).

## Task 15: Rollback proof and handoff
- [ ] On a copy or with the user's OK, prove the rollback command restores the original apps screen; switch forward again.
- [ ] Update HANDOFF.md: how to rebuild the image after an ERPNext update, the compose files to use, the rollback, and that the POS patch mount is separate.
- [ ] Final self-review against this plan; list unverified items.

## Risks
- A future ERPNext update changes `get_apps` or the dock; the app's test `test_apps_screen_only_ours` fails first. Cost: ERPNext tile returns until the app is updated.
- The new image must be rebuilt for each ERPNext version. The build is scripted.
- Remaining ERPNext text in emails, error pages and Setup screens is not promised away; record what is left.
