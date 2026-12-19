# Handoff (2026-12-09)

**Newest state is in "Status 2026-12-09" at the bottom; older sections below can be stale (image -7, live copy "NOT run").**

## Why this exists
`../pharmacy-inventory` (InvenTree + Nexa) is live but InvenTree has no accounting. The owner said they need full accounting
(ledger, journals, payments, banking, taxes, budgets, approvals) inside the system. So we are testing ERPNext. Country: Nepal.
If ERPNext passes, the plan is to move to it while data is tiny (production has only 6 parts, 6 stock items, 6 bills).
If batch/expiry or server size fails: stay on InvenTree and build only the accounting needed, or use ERPNext only for Accounts.
The production VPS runs only 4 containers capped at about 1.8 GB total (384m+128m+768m+512m); ERPNext RAM need is still unmeasured.

## What is running
- ERPNext v16.61.0 in Docker (Colima), compose project `pharma-erp`, file `frappe_docker/pwd.yml` (port bound to 127.0.0.1:8080 only).
- URL http://127.0.0.1:8080, login `Administrator` (password: ERP_ADMIN_PASSWORD in .env; local test only). A second user was created in the wizard (test email).
- Company `Test Pharmacy` (abbr TP), NPR, Nepal, fiscal year 16 Jul 2026 - 15 Jul 2027, warehouse `Stores - TP`.
- Start: `docker compose --env-file .env -p pharma-erp -f frappe_docker/pwd.yml up -d`   Stop: same with `stop`. Do NOT use `down -v` (deletes the site data).
- Colima was reset on 2026-12-01: 4 CPU, 6 GB RAM, 40 GB disk cap. If Docker does not answer, `colima restart` fixed it before.

## Gotchas learned the hard way
1. **Pull the image once before starting the stack**: `docker pull frappe/erpnext:v16.61.0` (7.7 GB). Starting on a cold cache pulls it
   about 9 times in parallel (one per service), unpacks it 9 times, and filled the Mac's disk three times, hanging Docker.
2. Watch free disk (`df -h /System/Volumes/Data`). Stop anything growing fast when free space is under 3 GB. The Mac is 113 GB and tight.
3. Colima's disk file does not shrink on its own; space freed inside Docker is not returned to the Mac.
4. REST API quirk: setting `taxes_and_charges` on a Sales Invoice does not fill the tax rows; add the `taxes` row explicitly.
5. v16 hides batches until Stock Settings `enable_serial_and_batch_no_for_item` is on (already on). Batch picking default is FIFO; we set
   `pick_serial_and_batch_based_on` = Expiry (already set).
6. The "Batch Item Expiry Status" report defaults to To Date = today + 30 days, so it looks empty. Use
   `http://127.0.0.1:8080/desk/query-report/Batch%20Item%20Expiry%20Status?from_date=2026-01-01&to_date=2027-12-31`.
   It only lists batches that still have stock.
7. VS Code Simple Browser may show a blank page for ERPNext (Frappe can block framing). Not tested. A normal browser works.

## Results so far (details in notes/01-batch-expiry-test.md)
- Test 1 batch + expiry: PASS. Sold 40 of an item with two batches; ERPNext took 30 from the earlier-expiring batch and 10 from the later one.
- Test 2 VAT 13%: PASS. Wizard created `Nepal Tax - TP` (sales and purchase, 13%, account `VAT - TP`). Invoice 1000 net -> 130 VAT -> 1130.
  Ledger entries correct. Cancelled invoices stay as Cancelled (cannot be deleted), consistent with IRD no-deletion rule (to confirm).
- Test 6 accounting: PASS for chart, journal, payment entry, purchase invoice VAT, budget block, reports (notes/02-accounting-test.md). Bank reconciliation and approval workflow still untested.
- Test records: item TEST-PARA-500, TEST-Supplier, TEST-Customer, batches TEST-B-EARLY (sold out) / TEST-B-LATE (80 left),
  receipts MAT-PRE-2026-00001/2, invoices ACC-SINV-2026-00001 (no VAT), -00002 (cancelled mistake), -00003 (with VAT).

## Added 2026-12-02 (details in notes/03-buying-approval-pos.md)
- Buying: Purchase Orders PUR-ORD-2026-00001/2 (100 x Rs5 + VAT = 565). Purchase Receipt MAT-PRE-2026-00003 (20 x Rs10) approved,
  fully billed on ACC-PINV-2026-00003 (Paid) but that invoice has NO VAT row (tax template must be picked by hand; set a default).
- Buying Settings: Purchase Receipt Required = Yes, Purchase Order Required = No.
- Approval workflow "TEST-Purchase Receipt Approval" (Draft -> Pending Approval -> Approved/Rejected), role "Purchase Approver".
  Self-approval is ON for testing; turn OFF for real use.
- POS: profile TEST-Counter-1 (Stores - TP, Cash). Opening entry POS-OPE-2026-00001. Sale ACC-SINV-2026-00004 had no VAT;
  profile now uses "Nepal Tax - TP" (13%) but a new sale has not been made yet. POS screen for admin@gmail.com not yet confirmed.
- Material Request is hidden for everyone (not needed for "core first"). Done by: (a) permissions emptied (one zero-access Custom DocPerm on
  role Maintenance User; do not delete it or the standard permissions come back), (b) two "Custom Sidebar" records (modules Buying, Stock).
  Administrator can still open it by URL. To restore: delete both Custom Sidebar records and use Role Permissions Manager -> Reset to default.
- Sidebar in v16 is "Sidebar" doctype (app-owned, not editable); site changes go in "Custom Sidebar".
- Retailer only (no manufacturing). Tried hiding unused modules with a site "Dock" record; it moved the module bar from the left to the top, so it was
  deleted. Modules are NOT hidden. Try another way (per-role module access / Module Def) only if the user asks again.
- Decided purchase flow (not built yet): PO -> PO approval -> store makes receipt from PO (batch, expiry) -> accounts makes invoice from receipt
  -> invoice approval -> payment. Hide Purchase Invoice 'Update Stock'. Reminder when a receipt is submitted. Retire the receipt workflow.
- Default purchase tax is Nepal Tax - TP. Planned: split VAT Input / VAT Output accounts. Ask accountant if any medicines are VAT-exempt.
- Left over: draft journal ACC-JV-2026-00002 (ask before deleting).

## Open work (README checklist)
- Item 2 POS speed/usability for counter staff - not tested.
- Item 3 RAM needed at pharmacy usage vs the 1.8 GB production cap - not measured (try `docker stats --no-stream` while idle and while working).
- Item 4 Nepal: PAN/VAT numbers on invoices, Bikram Sambat dates, IRD billing/CBMS requirement, whether medicines are VAT-exempt,
  DDA record-keeping. These need the owner's accountant; the list in README is from memory, not verified.
- Item 5 Branches: per-branch stock and permissions (also an open roadmap question for the owner).
- Item 6 Accounting: chart of accounts, journal entry, payment entry against an invoice, banking, budget, approval workflow, reports (GL, P&L, Balance Sheet).
- Also untested: selling an expired batch (should be blocked), returns/credit notes, purchase invoice with VAT.
- Last thing the user was told: expiry report looks empty by default (gotcha 6). They had not yet said whether they see an empty table or a blank page.
- Navbar insight: ERPNext's own top menu (Accounts, Selling, Buying, Stock...) already matches the module-group navbar the user wanted
  to build in InvenTree; the navbar redesign for InvenTree was dropped in favour of this evaluation.

## Where things are
- `scripts/erp.py`: small REST helper (login as Administrator, get/create/update/submit). Run with `python3 -I`.
- Backups of the old Docker volumes (Roster Odoo DB and files, local Supabase DB): `~/docker-volume-backups/2026-12-01/` (not part of this project).
- Roster (`../roster`) local dev data was in those volumes; the database is also not in GitHub or on the VPS (prod has its own).

## Suggested next step
Run Item 6 accounting checks through the API, then give the user simple URLs to view them. Then ask them for the accountant's answers on Item 4.

## Purchasing build (added later on 2026-12-02; full detail in notes/04-purchasing-build.md)
Built from `docs/superpowers/plans/2026-12-02-purchasing-build.md`. Flow: PO -> approval (role Purchase Approver) -> Receipt (stock up; bonus, batch, expiry, shelf, MRP, discount) -> Invoice (one click, Update Stock hidden) -> approval (role Accounts Approver) -> Payment.
- Safety: backup `~/pharma-erp-backups/2026-12-02-before-purchasing/`; `python3 -I scripts/undo_purchasing.py` removes what the setup made (list in `scripts/purchasing_manifest.json`) and restores settings/permissions. (Undo is tested only on a single field; the backup is the real fallback.) Re-run setup: `python3 -I scripts/setup_purchasing.py`. Tests: `python3 -I scripts/verify_purchasing.py` (80 checks, all pass).
- Test logins (local only, password set in .env (TEST_USER_PASSWORD)): test-shopadmin@ (purchaser), test-approver@ (PO approver), test-accounts@ (invoice approver), test-staff@ (stock user), all @example.com.
- Settings changed: Stock Settings over-receipt allowance 25% (free units go above the PO); Buying Settings "maintain same rate" OFF (bonus spread rate differs from PO rate); Submit permission on PO/Invoice only for the approver roles.
- Browser-checked 2026-12-02 (bonus script, batch auto-create, 7-column table, purchase-qty check). Item picker shows the brand name, not the generic name (see notes/04).
- Open: Shop Admin System Manager hole; POS + VAT sale; VAT Input/Output split; accountant questions; self-approval must be OFF for real use; real bank accounts and e-wallets; scratch POs cancelled and journal deleted; receipt MAT-PRE-2026-00006 is fully billed so left alone.
- Item naming (final, 2026-12-02): Item Code = brand + maker typed by staff (unique), Item Name copies it (POS/bills print it), Generic name = custom field required for group Medicine only. First table column labelled "Item Name". See notes/04.
- Naming changed (2026-12-02 late): Item Code = brand + maker, Item Name = generic name (customers' bills will print the generic name). Old "Generic name" field hidden. See notes/04 last section. This replaces the "Setup D" line above.

## Selling / POS build (added 2026-12-03; full detail in notes/05-selling-build.md)
Built from `docs/superpowers/plans/2026-12-03-selling-pos-build.md` (spec: `docs/superpowers/specs/2026-12-03-selling-pos-design.md`).
What a counter sale does now: POS screen (`/desk/selling/point-of-sale`, Sales Users land there after login) -> medicine price = MRP with VAT 13% INSIDE
(batch taken earliest-expiry first) -> Remark box and Prescribed by (doctor) box -> Cash, or credit for a real customer with a phone number -> bill "Zunkiree Bill"
(B.S. date, amount in words, return policy, Dispensed By) -> one POS session per day (open in the morning, close at night: `docs/pos-daily-routine.md`).

### How to run, check, undo
- Set everything up (re-runnable): `python3 -I scripts/setup_selling.py` (also applies the bill and the branding). Check: `python3 -I scripts/verify_selling.py` (full run about 5 minutes, takes `scripts/.verify.lock`; refuses if another run is active) and `python3 -I scripts/verify_purchasing.py` (80 checks). Both must be green. Never run two at once.
- Undo: `python3 -I scripts/undo_selling.py` removes what `scripts/selling_manifest.json` lists and restores the settings it changed. Backup before the build: `~/pharma-erp-backups/2026-12-03-before-selling/` (the real fallback: restore command in notes/05-selling-build.md).
- The Doctor DocType is custom: undoing it deletes the doctor records too. Take a backup first if real doctors exist.
- BACKGROUND WORKERS MUST RUN: containers `pharma-erp-queue-short-1` and `pharma-erp-queue-long-1`. They had been stopped for hours; jobs piled up (about 600) and ERPNext refused writes ("QueueOverloaded"). Fix: `docker start pharma-erp-queue-short-1 pharma-erp-queue-long-1`. Notifications, emails and scheduled jobs did NOT run before 2026-12-03. A test (`test_queue_workers_running`) fails when they are down.
- The patched POS screen: ERPNext's POS is a pre-built file in the Docker image. A patched copy is mounted over it by `frappe_docker/pos-patch.override.yml` (start containers with BOTH `pwd.yml` and the override). Build it: `python3 -I scripts/pos_patch/build_patch.py`; check/apply: `python3 -I scripts/apply_pos_patch.py [--check]`. Edit the patched file IN PLACE (a replaced file is not seen by the running container). After an ERPNext update the file name/hash changes: `apply_pos_patch.py` refuses and the patch must be rebuilt from the new file. Marker `/* ZUNKIREE-POS-PATCH v2 */`; a test fails if it is missing.
- Reports, scripts and `scripts/.s9_state.json` (the once-made POS session scenario; delete it only to redo that scenario).

### Needs a decision or real data before real use
- ALL names start with `TEST-`: the four selling reports (`TEST-Medicines with no selling price`, `TEST-MRP drift`, `TEST-MRP mismatch (older batch dearer)`, `TEST-Credit bills, customer has no phone`), the Client Scripts, the return policy, the payment terms, and the purchasing reports and workflows. Rename them (without the prefix) before real use.
- Company placeholders printed on the bill: DDA `TEST-DDA-0000`, PAN `TEST-PAN-000000000`, phone `+977-0000000000`. Enter the real DDA, PAN, phone and address on the Company. Branch name is on the POS Profile ("Main Branch"). Return policy wording is the user's own (from their bill); edit it in Terms and Conditions.
- B.S. DATE TABLE MUST BE EXTENDED BEFORE APRIL 2028: the bill prints a B.S. date only where three independent calendar sources agree (2080-2084 B.S., up to 12 Apr 2028) and prints BLANK after that. `test_bs_table_runway` fails 180 days before. The accountant or the user decides on the projected years (2085 onward, where the sources disagree). Data: `scripts/bs_table.json`.
- Prices: the selling price follows the newest receipt MRP only when the receipt is submitted in the BROWSER (Client Script). Receipts made by API or import need `python3 -I scripts/setup_selling.py` (catch-up). Real items have no MRP on any receipt yet. The "MRP drift" report shows where price and newest MRP differ.
- Credit: default limit Rs 500 and 30 days (block `CREDIT` at the top of `scripts/setup_selling.py`). Only role `Credit Manager` (nobody holds it) and Administrator may change limits or go over them. Walk-in has a Rs 0.01 limit = cash only. The PHONE rule (credit needs a customer with a phone) is enforced in the browser only (POS screen and desk form); API or import sales can bypass it: the report "Credit bills, customer has no phone" is the safety net.
- Self-approval is ON (tests): turn it OFF for real use. A Shop Admin can give itself System Manager: fix before real use.
- Open since earlier: accountant questions (VAT-exempt medicines, VAT Input/Output split), real bank accounts and e-wallets, customer returns/credit notes, expiry write-off, "Tax ID" field next to "PAN/VAT no." on Customer (hide later).
- Landing: the role `Sales User` has NO home page of its own (cleared in Task 27e: it sent admins to POS too). `brand.js` decides: counter staff (Sales User, not System Manager) -> POS, everyone else -> Setup Home. The "Get to know ERPNext" Home card is switched off by marking the Module Onboarding "Organization Onboarding" complete (undo restores it).
- Branding: name Zunkiree Pharma and a "+" logo are set (login page, navbar, tab title, favicon, Help menu hidden; values in `scripts/brand.json`), and since 2026-12-03 the apps screen shows ONE blue "Z" tile "Zunkiree Pharma" and the left rail logo is the blue Z (branding app and image: see "Branding app and Zunkiree image" below).
- "Get PDF" now works (fixed in the custom image, 2026-12-03): the bill prints to a one-page A4 PDF with a monospace font. Before the image, Chromium could not start in the container.
- A physical paper print and the user's own walk-through (cash sale with remark and doctor, credit sale and later payment, print, close and open) are NOT done yet: the user needs to do them.

### TEST data left behind (all local, safe to remove only through the undo/clean-up steps)
- Users (password set in .env (TEST_USER_PASSWORD), @example.com): test-seller (Sales User, Accounts User, Stock User: sells but cannot exceed limits), test-salesonly (Sales User only), test-shopadmin, test-approver, test-accounts, test-staff, test-newstaff.
- Customers: Walk-in (the real cash customer, keep), TEST-Customer, TEST-Credit Co (limit 500, has a phone), TEST-No Phone.
- Doctors: TEST-Dr Sharma (NMC TEST-12345), TEST-Dr Browser.
- Items (the TEST-MRP-*, TEST-S2-FIFO, TEST-NOPRICE and TEST-ZEROPRICE ones are group Medicine; TEST-PARA-500 is not): TEST-PARA-500, TEST-ITEM-A/B, TEST-Crocin Advance 500 - GSK, TEST-Dolo 500 - Micro, TEST-MRP-UP/-DOWN/-HAND/-OLD/-ZERO, TEST-S2-FIFO, TEST-NOPRICE, TEST-ZEROPRICE (plus items from the purchasing build).
- Submitted sales (cannot be deleted): ACC-SINV-2026-00009, -00010 (unpaid credit), -00011, -00013 (TEST-S3-credit-300, paid), -00023 (doctor and remark), -00030 (S2, two batches), -00032, -00033, -00034, -00035 (unpaid, customer without phone, on purpose for the report), -00037 and later ones made by the tests (part-paid TEST-S3-part-paid, TEST-S3-bypass paid off). Drafts -00007 and -00008 were the user's own Checkout tries (not touched).
- Submitted purchase receipts from the price tests: MAT-PRE-2026-00017 to -00021, -00028 to -00036; POS sessions POS-OPE-2026-00001 to -00006 (00006 is open: close it at night).
- 36 unused Desktop Icon records generated when the "Desktop Icons" navigation mode was tried (listed in the manifest; harmless).


### Branding app and Zunkiree image (added 2026-12-03; detail in notes/05-selling-build.md, Tasks 13 to 16)
- Images (2026-12-04): the compose override names `zunkiree/pharma:v16.61.0-7` (built 2026-12-04: adds the logo click and the open-on-home redirect, hides the switched-off rows in the arrange list; recreate with the three-file command to run it). Kept as backups: `-3` (logo click + arrange list), `-2` (id 076bfb24ad96; ERPNext v16.61.0 + the branding app `zunkiree_pharma` + a Chromium launcher + Liberation fonts + the Z logo, the two-line tile name and no Flow button). Earlier tag `zunkiree/pharma:v16.61.0-1` (id a37f90d98790) stays in Docker: to go back to it change the tag in `frappe_docker/branding-app.override.yml` to `-1` and run the same `up -d` command (the app stays installed). The ORIGINAL `frappe/erpnext:v16.61.0` (id 770bfbdc69fb) must also stay: it is the full-rollback target. Do not run `docker system prune`. After any image change that touches hooks.py, also run `bench --site frontend clear-cache` inside the backend container (the site caches the old hooks; see Task 27d in notes/05-selling-build.md).
- START THE STACK WITH THREE FILES: `docker compose --env-file .env -p pharma-erp -f frappe_docker/pwd.yml -f frappe_docker/pos-patch.override.yml -f frappe_docker/branding-app.override.yml up -d`. (`pwd.yml` = the stack, `pos-patch.override.yml` = the patched POS screen mounted from the host, `branding-app.override.yml` = the custom image for the 8 Frappe services.) The POS patch mount is separate from the image.
- What the app does (hooks only, no doctypes, no data): retitles the ERPNext tile to "Zunkiree Pharma" with the blue Z, hides the Framework tile, swaps the ERPNext logo in the left rail for the Z. Brand values come from `scripts/brand.json` (name, logo "+", tile_logo "Z"), baked into the image at build time.
- Rebuild after an ERPNext update: change the version tag in `frappe_docker/Dockerfile.pharma`, `frappe_docker/branding-app.override.yml` and `scripts/build_branding_image.py`, run `python3 -I scripts/build_branding_image.py` (about 2 minutes), run the image tests in `scripts/verify_selling.py`, then recreate with the three files, `bench --site frontend migrate`, `clear-cache`, and re-run `python3 -I scripts/setup_selling.py`. The POS patch must also be rebuilt for the new ERPNext POS file (`scripts/pos_patch/build_patch.py`).
- ROLLBACK (written, NOT run live: unverified). ORDER MATTERS: (1) while the new image still runs: `docker exec pharma-erp-backend-1 bench --site frontend uninstall-app zunkiree_pharma --yes`; (2) then `docker compose --env-file .env -p pharma-erp -f frappe_docker/pwd.yml -f frappe_docker/pos-patch.override.yml up -d --force-recreate backend frontend scheduler queue-short queue-long websocket configurator`; (3) `clear-cache`. If the image is switched back FIRST, the database still lists the app and every request fails. Only the static part is tested (`test_rollback_compose_uses_original_image`). Restore point before the switch: `~/pharma-erp-backups/2026-12-03-before-branding-app/`. Incident, 2026-12-03: step (1) alone was run once by mistake and reversed at once with `install-app` + `clear-cache` (no recreate); `uninstall-app` printed "Backing up..." but no separate backup file appeared.
- Things that changed with the new image: Get PDF works; ERPNext's `migrate` re-synced the Help menu from 7 entries to 3 (all hidden) and removed the "Frappe Framework" desktop icon (35 icons now). `migrate` can re-sync other standard records: after every migrate re-run `python3 -I scripts/setup_selling.py` (it re-hides the Help menu and the onboarding).
- ERPNext onboarding cards and tutorial videos are switched off (the client must not see ERPNext's trainer videos): all 9 Module Onboardings are marked complete and the 30 step video links are blanked (old values in the manifest). A scan of 20 screens (Home, every module page, POS, lists) found none. Opt-in browser scan: `BROWSER_SCAN=1 python3 -I scripts/verify_selling.py` (or `python3 -I scripts/scan_screens.py`).
- Shipped in image -2 (2026-12-03): the tile name wraps onto two lines (`test_tile_label_css_lets_the_name_wrap`), the Z replaces the green "+" on the login page, navbar and favicon (`logo` in `scripts/brand.json`), and the unused "Flow" button is hidden for everyone (CSS + JS in the app, plus a site Dock layer that hides Flow's dock entry; `test_flow_hidden_from_the_navigation_bar`, `test_flow_button_rule_in_branding_app`). After `docker compose ... up -d` Compose can leave containers with hash-prefixed names (`<hash>_pharma-erp-backend-1`): rename them back with `docker rename` (the scripts use the plain names).
- Not scanned and may still say ERPNext/Frappe: emails, error pages, the Setup screens, ERPNext's own PDF footers of standard formats.
- Tests that need the image or a browser: the image tests fail on a machine without the image (build it first); `RECREATE_TEST=1` (recreates 2 containers) and `BROWSER_SCAN=1` are opt-in.

### Retailer view: Manufacturing hidden, Manufacturer kept (added 2026-12-03, Task 17; detail in notes/05-selling-build.md)
- The navigation bar shows Setup, Accounting, Selling, Buying, Stock and Assets. Manufacturing, Projects and Quality are hidden for everyone (the user's decision); Assets stays visible by decision until the accountant says. Only the bar entry is hidden: nothing is deleted. BOM and Work Order are still searchable in the search bar (shop users keep read rights on purpose). Undo: `python3 -I scripts/undo_selling.py`.
- Item form: Manufacturing and Quality tabs are hidden; Manufacturer and Manufacturer Part No. are on the first tab (Details), under Item Name.
- WHERE TO ADD A MANUFACTURER (three ways): (1) Stock or Buying menu, last entry "Manufacturer", then New; (2) from any Manufacturer box (Item form, purchase lines) click "Create a new Manufacturer": a short pop-up asks Short Name (required) and Full Name; (3) on the medicine (Item) form, the Manufacturer box on the Details tab (same pop-up). Who can add: Purchase User, Purchase Manager, Stock Manager, System Manager. Sales and Accounts roles and Stock User can only look. Only Stock Manager and System Manager can delete. Permissions: read, report, print, email for Stock User and the Accounts roles; plus write and create for Purchase User, Purchase Manager and Stock Manager; delete only Stock Manager and System Manager; export and share only System Manager. After a migrate or an ERPNext update re-run `python3 -I scripts/setup_branding.py`. TEST-Maker A, B and Popup are test data.

### Units: Pcs, Strip, Box and others (added 2026-12-03, Task 18; detail in notes/05-selling-build.md)
- Every medicine counts stock in the base unit **Pcs** (new items; old TEST items stay on Nos). Strip and Box are extra units on the item (UOMs tab). Medicines are sold in **Strip** at the counter by default; loose tablets are one click away (the unit box on the POS item card). Prices follow the unit automatically (piece price x pieces in the unit).
- To set the units of a medicine: open the Item, Details tab: fill **Pcs per Strip** (e.g. 10) and, if there is a Box, **Strips per Box** (e.g. 10). On Save the UOMs tab fills itself: Strip = 10, Box = 100. Strips per Box without Pcs per Strip is refused. Other units (Bottle, Carton, Tube, Vial) are added by hand in the UOMs tab; a hand-added row is never touched. Liquids are sold as whole bottles; units are whole numbers only.
- Buying: pick the unit on the purchase row (Box, Strip, Pcs). Type the MRP of THE UNIT YOU BUY ("MRP per unit bought"); the system works out the MRP per piece. A unit that is not in the item's table is refused in the browser; the report "Unit not in item table" lists rows made any other way (import/API). 7 old TEST rows are listed there on purpose.
- Bill: quantity in the unit sold ("0.4 Strip" when a strip is split over two batches); the unit shows only when it is not the base unit.
- Changing a Strip/Box factor later: ERPNext allows it; old documents keep their factor. Items made by API, import or the quick-add pop-up do NOT fill the UOMs table (those paths skip the form script; the boxes are not in the pop-up on purpose): open such an item on the full form, fill Pcs per Strip / Strips per Box and Save.
- Needs a human: the user's own walk-through in the POS screen (sell a Strip and a loose Pcs on one bill).

### Login splash (added 2026-12-03, Task 19)
- The picture shown while the login page and the desk load is now the blue Z (Website Settings "splash image", set by `setup_branding.py`; ERPNext's own blue "E" came from its hooks). Undo restores the empty value. ERPNext's logo files still appear in the desk page's boot data (replaced in the browser by the branding app) and in the Help > About dialog (Help is hidden): `python3 -I scripts/scan_logo_refs.py` lists them. Emails use the Z as brand logo.

### Adding a counter person (found 2026-12-03 while trying the POS as test-seller; detail in docs/pos-daily-routine.md)
- A new counter person must be added to the POS Profile's **Applicable for Users** table, or their "Create POS Opening Entry" box has an empty profile list. Run the report "TEST-Counter staff not on the POS Profile" to see who is missing.
- ERPNext lets only **Sales Manager / System Manager** create or submit a POS Opening Entry and POS Closing Entry: a plain Sales User (like test-seller) cannot open or close the counter ("No permission for POS Opening Entry"). DECIDED by the owner (2026-12-03, Task 20): any Sales User opens and closes the counter (Custom DocPerm on both doctypes: read, write, create, submit, print, report; no cancel/delete/amend/export/share; undo = permission reset). Proven with test-seller on TEST-Counter-2 (open, sell, close; expected cash 100 = counted). The owner should know this lets counter staff close the drawer.
- Only one POS session can be open per profile at a time ("POS Opening Entry Exists"); a second counter person needs their own POS Profile or must wait for the shift to be closed.
- The POS click-through with unit lines (Strip, Pcs, Carton) was NOT done: it needs a second session on TEST-Counter-1 while the Administrator's session POS-OPE-2026-00006 is open (not allowed, and not mine to close). Still open for the user's own walk-through.

### Purchase tables, POS box label (added 2026-12-03, Tasks 21b and 22)
- Receipt table (10 columns, user's own list, 2026-12-04, replaces the Task 22 list): Item Code, Item Name, Batch no., Expiry date, Purchase qty, Bonus qty, Rate, Unit, Amount, Warehouse (label "Warehouse", was "Accepted Warehouse"). MRP per unit bought (still editable, still drives the selling price), Pieces per unit and Shelf no. are in the row's pop-up. "Rate (as on supplier bill)" is "Rate" on the receipt. Purchase Order table (7 columns): Item Code, Item Name, Qty, Unit, Rate, Amount, Manufacturer (last: its place in the form); NO Required By, Target Warehouse or Pieces per unit column. Purchase Invoice table (9 columns): Item Code, Item Name, Batch no., Expiry date, Purchase qty, Bonus qty, Rate, Unit, Amount; the MRP is read-only in the row pop-up. Header "UOM" is "Unit" on all three tables and the order's "Quantity" is "Qty" (2026-12-04). A user's own gear ("Configure Columns") choice overrides the shop list in their browser: Reset to default. TRAP: re-running setup_purchasing.py puts the old receipt columns back; always run setup_units.py (or setup_selling.py, which calls it) right after.
- POS payment screen: the stray word "undefined" next to Remark and Prescribed by is gone (patch file only; counter staff press Ctrl/Cmd+Shift+R once).
- Four purchase checks (2026-12-04, Task 26, browser form only): receipt Medicine rows need Expiry date and MRP per unit bought; an empty order Required By fills itself with the order date; the invoice needs the Supplier Invoice No (returns exempt). Report "TEST-Missing purchase details" lists what API/import let through. Rename the TEST- scripts and report before real use.
- DECIDED by the owner (2026-12-03): any Sales User may open a session and close ANY counter session (tested: test-seller closed test-shopadmin's session). This is fine for the shop; no change needed and not an open risk.

### Passwords are not in any file (Task 23, 2026-12-03)
- The test-user password, the Administrator password and the database root password are read from environment variables, with local defaults in the UNTRACKED file `.env` at the project root (copy `.env.example` and fill in: ERP_ADMIN_PASSWORD, TEST_USER_PASSWORD, DB_ROOT_PASSWORD). Scripts use `erp.secret()` (environment first, then `.env`); docker compose needs `--env-file .env` (every command in these notes has it) and stops with a clear message if DB_ROOT_PASSWORD or ERP_ADMIN_PASSWORD is missing. The values in `.env` must equal the ones the running site was created with, or compose would try to recreate the database container. `test_no_secret_values_in_files` fails if a password value appears in a tracked file.

### The shop's real details on the bill (Task 24, 2026-12-03)
- Shop name, address, DDA no., PAN and phone are printed from the Company record (shop name: field "Shop name (printed on the bill)"; address: the Address linked to the POS Profile). Their values live ONLY in the untracked `.env` (SHOP_NAME, SHOP_ADDRESS, SHOP_DDA, SHOP_PAN, SHOP_PHONE; see `.env.example`) and are written by `python3 -I scripts/setup_selling.py`, which fills only fields that are empty or still a TEST value (it never overwrites a real value or a value typed by hand). To change a detail later: edit it on the Company or Address in the browser. On the VPS put the same five names in its `.env`. Undo restores the original values.

### Deployment to pharma-inventory.zunkireelabs.com (added 2026-12-04; full text in docs/deploy.md)
- Files: `docker-compose.yml` (production stack, Traefik on network `hosting`, image built on the server, passwords from `.env`), `.github/workflows/deploy.yml` (push to `main` only), `.github/workflows/rollback.yml` (by commit id). Everything is UNCOMMITTED and nothing ran on the server or GitHub: commit, push and the first deploy wait for the lead's review and the user's explicit OK.
- Validated locally on a throwaway copy of the stack (own project name, removed afterwards; the local stack was not touched): boots from nothing (site created in about 6 minutes), ping = pong, login works, 3 apps installed, patched POS file served, redeploy recreates nothing, migrate/clear-cache/backup/restore work; both workflows pass `actionlint`.
- Two things the test found and fixed: a new site has the scheduler OFF (now enabled once in `create-site`), and the web container is "healthy" BEFORE the site exists (the workflow now also waits for `create-site` to finish with exit 0).
- The live site starts EMPTY. The setup scripts hard-code company `Test Pharmacy` / abbreviation TP and create TEST- records and test users, so they must NOT be run on the live shop as they are: see "First boot" in docs/deploy.md for the exact TEST- list and the proposed change (company/prefix settings, a production mode without test data, `ERP_BASE` to run them from a computer against the live address).
- Backup to another machine is only PROPOSED (docs/deploy.md), not enabled.
- Uncommitted app/script changes in the working tree that are not part of this task (hooks.py, brand.css/js, setup_*.py, verify_*.py, manifests, notes) must be committed before the first deploy or the live site will not have them.

### Live copy of the local data (prepared 2026-12-04; WAS RUN on 2026-12-05, see Status 2026-12-09; docs/data-copy.md)
- Plan (user's option B): restore a SANITISED backup of the local site into the live site, after the pipeline PR is merged and the deploy is green, with the user's explicit OK. The sanitised files and the new Administrator password are on the Mac in `~/pharma-erp-backups/2026-12-04-live-copy/` (outside the repo; `raw/` is the unsanitised backup: delete it afterwards).
- Sanitised in a throwaway: Administrator gets a random password, the 7 test users are disabled, API keys and sessions removed. Left as they are: TEST- data, the company "Test Pharmacy", the accounts (Administrator new strong password; **admin@gmail.com System Manager with a WEAK password that the first check missed: set a strong password or disable it**; anish@ and sadin@ enabled with NO password; anishbalami3636@ with a password of unknown strength; 7 test users disabled), and a local POS shift that must be closed on the live site before the first sale. Rule after the miss: inspection output is never filtered with an anchored match, and every user inspection cross-checks counted users == tabUser (docs/data-copy.md).
- Full ordered commands, rollback (a backup of the live site is taken first) and what is unverified: docs/data-copy.md. Pipeline changes and first-time install on the live site: docs/deploy.md.

## Status 2026-12-09 (replaces the stale lines above)
- **Local:** image `zunkiree/pharma:v16.61.0-10`, 8 containers. Suites last green on -9 (selling 175/175, purchasing 80/80); NOT re-run on -10.
- **Live** (https://pharma-inventory.zunkireelabs.com, server Kangchenjunga): live data copy was DONE on 2026-12-05 (cleaned copy of local data: company "Test Pharmacy", TEST- records). PR #5 (remove ERPNext/Frappe doc links, image -10) merged, deploy green, ping 200. The user has NOT yet confirmed "Learn more" is gone on the Item form. Live is testing: NO backups until the user says so.
- **Git:** local branch `fix/remove-erpnext-doc-links` (already merged). Uncommitted: HANDOFF.md, notes/05-selling-build.md, docs/data-copy.md, docs/data-copy-handover.md, scripts/data-copy-postcheck.sh. New work: new branch from origin/main. Ask before commit/push.
- **User to do:** hard-refresh live (Ctrl/Cmd+Shift+R) and check the Item UOMs tab; close old POS shift POS-OPE-2026-00006 on live; on the server `rm -r ~/pharma-restore` and delete `~/data-copy-postcheck.sh`.
- **Never run `scripts/setup_*.py` on live** as they are (hard-coded "Test Pharmacy", create TEST- data).
- **Q&A answers given (no changes made):**
  - POS number on an item card = stock in the POS Profile's warehouse (green >10, orange 1-10, red 0). Its unit (Pcs or Strip) NOT checked.
  - POS takes stock only from the warehouse on the POS Profile. That box accepts only a leaf warehouse (VERIFIED in container: filters is_group = 0, pos_profile.py throws "cannot be a group"), never a group.
  - Shelves: way 1 = "Shelf no." in the receipt row pop-up (recommended, small shop). Way 2 = a NEW group warehouse "Store - TP" with shelf warehouses under it + Material Transfer; "Stores - TP" cannot become a group once it has stock (ERPNext rule, NOT tried here).
  - Units: Default UOM = base unit (Pcs, locked once stock exists). Conversion factor = base units in ONE of that unit (Bundle = 20 -> 1 Bundle = 20 Pcs). Strip/Box come from the Details-tab boxes; other units are added by hand in the UOMs tab (create the UOM first). Default Sales/Purchase UOM only choose what shows first.
  - Receipt columns: gear icon is per user; "Reset to default" restores the shop's 10 columns.
  - Delivery Note is standard ERPNext, unused for counter sales. User said LEAVE IT (do not hide).
- **Unverified:** non-leaf warehouse conversion block; POS with shelf warehouses; whether gear choices are per user or per browser; exact v16 Item-form labels; shelf no. visibility after receipt; emails/PDFs/error pages scanned for ERPNext/Frappe links; selling an expired batch; customer returns/credit notes; expiry write-off; POS close with cash shortfall.
- **Open questions for the user:** add a "Pcs per Bundle" box on Item Details or keep the UOMs tab only? Test shelf/warehouse behaviour locally with TEST- warehouses? Run the 2 pending `zun` updates?
- **Next:** (with OK) run selling then purchasing suites on -10 (never in parallel); teach cash/credit sale and POS close with shortfall on a local TEST- shift; build/plan customer returns first, then expiry write-off, cash-to-bank deposit. Before real shop use: production mode for setup scripts (or clean reset of live), remove "Test Pharmacy", passwords for the 2 colleague accounts, self-approval OFF, Shop Admin System Manager hole, hide Tax ID on Customer, counter staff on the POS profile, accountant questions.

## Status 2026-12-13 (replaces the Local line and the Git line of the 2026-12-09 status)
- **Local:** image `zunkiree/pharma:v16.61.0-11` (platform name "Zunkiree ERP"), 8 containers. Green on -11: selling 175/175, purchasing 80/80. Counts of 27 tables identical before and after.
- **Git:** branch `feature/platform-name-zunkiree-erp`, all UNCOMMITTED (brand.json x2, hooks.py, erp.py, tenant.py, setup_company.py, setup_selling/units/purchasing.py, verify_selling.py, branding-app.override.yml, build_branding_image.py, docs). Commit, push and PR need the user's OK; never merge (a merge deploys live). Live still runs -10.
- **Multi-tenant (docs/multi-tenant-plan.md):** phase 0 done locally; phase 2 (platform vs pack) partly: `scripts/tenant.py` (TENANT_COMPANY/ABBR/PREFIX/DEMO) + `scripts/setup_company.py` make a new empty site; proven on a throwaway site (0 TEST- records, only Administrator + Guest). Recipe: docs/add-a-business.md. New-site order: setup_company, setup_purchasing, setup_selling.
- **Decided addresses:** start page `erp.zunkireelabs.com`; each business `<business>.erp.zunkireelabs.com` (wildcard DNS `*.erp.zunkireelabs.com` done; one certificate per business by HTTP-01, no wildcard certificate; the earlier pharma-subdomain decision was replaced on 2026-12-14); `pharma-inventory.zunkireelabs.com` stays as an alias of site `frontend`. Tested locally: with `FRAPPE_SITE_NAME_HEADER` removed, an alias works only with a link `sites/<alias> -> frontend` in the sites volume (else 404). Not tested: Traefik, sockets, pipeline creating the link.
- **Per-site undo lists:** `SELLING_MANIFEST` / `PURCHASING_MANIFEST` env variables (already in the scripts) must be set for a new site, else its entries land in the tracked manifests of the test site (this happened once on a throwaway and was reverted).
- **Fixed for empty sites:** Strip/Box units, role Purchase Approver, approval workflow states/actions are now created when missing (they had been made by hand on the test site).
- **Suites rewrite `scripts/selling_manifest.json`** (new branding record ids); decide before commit whether to include it.
- **Next / open:** several sites in one stack (phase 1), pipeline for many sites (phase 5), infra (phase 6), branding on a new site, address step with real SHOP_ADDRESS, hand-over of live to Nexa only with the lead's and the user's OK.


## Status 2026-12-15: Nexa Pharmacy is on live
- **Live now:** site `nexa.erp.zunkireelabs.com` (own database, same containers): company Nexa Pharmacy (NP), POS Profile Counter-1, customer Walk-in, 0 items, 0 TEST- records, users Administrator + Guest. Valid certificate; `pharma-inventory` still answers 200. PR #13 (routers) merged and deployed. Run by infra-ops over SSH (option a, no workflow); scripts: setup_company, setup_purchasing, setup_selling. Shop details are empty (`TENANT_DEMO=0`, no prefix): add them later in `/root/tenant/nexa/shop.env` and re-run `setup_selling`.
- **Server paths:** `/root/tenant/nexa/shop.env` (600, five keys, empty values), `/root/tenant/nexa/manifests/` (selling.json, purchasing.json: the undo lists). Project folder `/home/zunkireelabs/devprojects/webapps/pharma-erp-prod`; on that server `~` is `/root` (use that path in `-v` mounts).
- **Admin password:** a temporary one was generated on the server, shown once to the owner, who logged in and changed it in the browser on 2026-12-15 (reported by the owner, not seen by us). It is in no file. `frontend` was not touched except the usual migrate.
- **Lessons:** the setup container needs `scripts/` AND `assets/` mounted; bench has no `get-config`; frappe python must start in `sites/`; the memory gate (1500 MB available) was met only barely (run 2 used 1200); server has ~2 GB spare shared with other projects.
- **POS shift:** POS-OPE-2026-00006 on live was closed by the owner (live shows 0 open).
- **frontend counts:** saved before (05:02Z) and after Nexa; the later counts are higher (an invoice, a bill, a POS shift, an item): explained by the owner (someone used the test site), not proven by logs.
- **Image tag:** the live backend image is named `pharma-erp-prod:latest` (not the tag `zunkiree/pharma:v16.61.0-11`). The `-11` code is live: the owner reports the Item form on the test site shows "Zunkiree ERP" with no "Learn more" (reported by the owner, not seen by us).
- **Nexa branding:** the owner reports Nexa shows "Zunkiree ERP" and the logo (reported by the owner, not seen by us).
- **Not checked:** realtime in a browser, backups (still off by decision), roles and colleague accounts on Nexa.

## Status 2026-12-18 (local work, not yet on live)
- **Done locally, three commits on `feature/product-name-generic-maker`** (PR open, not merged): B `f34ed14` (Buying Settings "Purchase Receipt Required" = Yes; it had been set by hand on the test site only, so Nexa and any new site had No), A1 `332c1dc` (Item Code automatic and never shown; item column headed "Product Name"; brand.js shows names only), A2 `1235a54` (Product Name / Generic Name / Manufacturer, duplicate rule in `branding_app/.../items.py`, bill and 3 reports, swap script). Local image `zunkiree/pharma:v16.61.0-13`. Suites on the local site: purchasing 105/105, selling 178/178.
- **Local item count is 24, not 28.** The local one-time swap of the TEST items (`scripts/swap_items.py`, undo from `scripts/item_swap_manifest.json`) was applied on the local site only; it is NOT part of any deploy and talks to the local container. Nexa has 0 items: no swap there.
- **Pending apply (needs the user's OK):** merge deploys image -13 to production (short downtime); then on each site `setup_purchasing.py`, then `setup_selling.py` (calls `setup_units.py` and the bill print format), then `bench --site <site> clear-cache`. Run by infra-ops, one site at a time. Never run the setup scripts on a site with real data without reading `docs/add-a-business.md`.
- **Known limits:** Generic Name and Manufacturer "required for Medicine" are form rules only (API/import can skip them); the grey Item Code in the item picker, the code in the address bar/tab title and batch-id naming are untouched; test items with fixed codes (setup_units, verify_selling) assume a site that already has them.
- **Next:** Piece C (Nepali dates beside English dates, Nepali fiscal years 2083/84 to 2085/86 confirmed by the owner).

## Piece C (Nepali dates and fiscal years): local only, applying to live needs these steps
- **What it is:** a "Date (B.S.)" text field beside the English date on Sales Invoice (date, due date), Purchase Invoice (date, bill date, due date), Purchase Receipt, Payment Entry and Purchase Order. One list drives everything: `branding_app/.../bs_dates.py` `FIELDS` (generated files: `bs_calendar.py`, `public/js/bs_dates.js`, `scripts/bs_fields.json`; regenerate with `python3 -I scripts/build_bs_dates.py`). Verified B.S. years are 2080-2084 (to 12 Apr 2028); outside them the field stays blank and nothing is blocked. A due date that ERPNext works out from payment terms stays ERPNext's; its B.S. field is then read-only.
- **Apply to a site, in this order, after the production deploy of PR #15:** image `v16.61.0-14` (or later) -> `setup_purchasing.py` (creates the 8 fields) -> `setup_units.py` -> `setup_fiscal_years.py` -> `bench --site <site> clear-cache`. Both sites (`frontend` and Nexa). Staff press Ctrl/Cmd+Shift+R once.
- **Fiscal years:** the three years the owner confirmed on 2026-12-18 (2083/84 = 2026-07-17..2027-07-16, 2084/85 = 2027-07-17..2028-07-15, 2085/86 = 2028-07-16..2029-07-15) are in `FISCAL_YEARS` in `setup_company.py`. ERPNext does not let a saved Fiscal Year change its start date, so for an EXISTING record `setup_fiscal_years.py` writes straight into the database through `docker exec` (set `CONTAINER`, `SITE`, `FY_MANIFEST` outside the clone; plain python3 on the host, docker CLI needed). **Take a backup of the site first.** The old values go into the undo file before anything changes; re-running changes nothing; `--undo` restores.
- **Not done:** old documents are NOT backfilled: their B.S. field stays blank until a draft is saved again (submitted ones stay blank). Ask the owner before any backfill. B.S. 2085 onwards is blank until the owner names a calendar source.
