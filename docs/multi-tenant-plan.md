# Plan: Zunkiree ERP as a multi-tenant platform (2026-12-13)

Goal: one running system, many separate businesses (tenants). First new tenant: **Nexa Pharmacy** (empty start, real shop details).
Decided by the lead: platform name is **Zunkiree ERP**; organization name is typed first, then the user is sent to that business's own address and logs in there.
Addresses (decided by the lead): start page `erp.zunkireelabs.com`; each business `<business>.erp.zunkireelabs.com`, e.g. `nexa.erp.zunkireelabs.com` (DNS wildcard `*.erp.zunkireelabs.com`, but one certificate per business, no wildcard certificate; the business type is NOT in the address, "pharma" is only the name of the pack). Changed by the user on 2026-12-14: the earlier `<business>.pharma.zunkireelabs.com` idea is dropped. The present test site stays at `pharma-inventory.zunkireelabs.com` (to be registered as an address alias of site `frontend`; unverified, test in phase 1).
Still to confirm: Nexa starts empty (assumed yes).

## Rules for the whole plan
- Local first, on a throwaway site. Live only with the lead's explicit OK, one phase at a time.
- All test records start with TEST-. No commit, push, merge or server change without the user's OK.
- After every phase: check the first site's data is unchanged (same counts as before).
- Announce restarts, POS-session closes and full suite runs before doing them.

## Phases

| # | Phase | Result | Done when | Needs |
|---|-------|--------|-----------|-------|
| 0 | Platform name (files done on branch `feature/platform-name-zunkiree-erp`) | "Zunkiree ERP" in brand.json, hooks.py, verify_selling.py | Image -11 built, `setup_branding.py` re-run, apps screen shows the new name | OK to build and restart local |
| 1 | Second empty site, locally | Two sites in one stack, each opened by its own address (e.g. `a.localhost`, `b.localhost`) | Both open; site 1 counts unchanged; remove the fixed-site header (`FRAPPE_SITE_NAME_HEADER`) in a throwaway copy of the compose file; the old address `pharma-inventory.zunkireelabs.com` must still open `frontend` (alias) | OK for throwaway stack |
| 2 | Split setup scripts: platform vs pharmacy pack | Platform script: company, NPR, VAT 13%, users. Pharmacy pack: batch/expiry, units, bill, POS, purchase columns. Production mode: company name from settings, no TEST- data, no test users | Throwaway site 2 gets platform + pack with no TEST- records; existing suites still pass on site 1 | OK to run suites (announce) |
| 3 | "Add a business" recipe | One documented command list: create site, install apps, platform setup, pack, shop details | A third throwaway site is made from the recipe only | none |
| 4 | Organization-name start page | One box at a fixed address; lookup list name to business address; "not found" shows nothing else | Typing a known name lands on that business's login; unknown name shows only "organization not found" | none |
| 5 | Pipeline for many sites | Deploy runs migrate, clear-cache, scheduler for every site, not only `frontend`; backup step covers every site (when backups are switched on) | Workflow linted (`actionlint`); dry run on a throwaway stack | Hardik owns the pipeline: review |
| 6 | Infra for live | DNS for `erp.zunkireelabs.com` and `*.erp.zunkireelabs.com` (done); per-business certificates by Let's Encrypt HTTP-01 on the shared Traefik v2.11 (no wildcard certificate, decided 2026-12-14); start page service in the compose file; spare memory checked, GitHub secret for Nexa admin password | Infra confirms in writing | Hardik / infra |
| 7 | Nexa Pharmacy on live | New site from the recipe; real shop details (name, PAN, DDA, phone, address); site `frontend` unchanged | Login works at Nexa's address; first site counts unchanged | User's explicit OK |

## Order and branches
- Phases 0 to 5 are code and local only. Phase 6 can run in parallel (a message to Hardik).
- Phase 7 only after 1 to 6.
- Each phase is its own branch from `origin/main` and its own PR; merging to `main` deploys live.

## Risks
- Memory per extra site is not measured; infra decides limits.
- A deploy updates every business at once; a bad update hits all (hence phase 5 and the rollback workflow).
- Live has NO backups (testing). Before a real business with real data goes on live, backups must be switched on (user decides when).
- `setup_*.py` must never be run on live as they are.

## Not covered yet (separate later work)
- Industry packs for non-pharmacy businesses.
- Per-tenant logo and name from the branding app (unverified whether it supports it).
- Items from HANDOFF "before real shop use" (colleague passwords, self-approval, Tax ID, etc.).
