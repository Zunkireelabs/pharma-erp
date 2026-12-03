# Selling / POS Build Plan

> **For the executor:** use superpowers:executing-plans, done natively (project rule: no subagents). Not a git repo, so there are no commits. The ledger is `notes/05-selling-build.md`: append one line per finished task (`Task N: complete, <test command> -> <result>`) and one `Ruling:` line for every deviation from this plan. Steps use checkboxes. The user wants to be walked through screens slowly, one step at a time, in their own browser; use `agent-browser` only when asked and close it afterwards.

**Goal:** Build the approved selling flow (POS cash and credit sale, VAT inside MRP, Remark, Prescribed by, Nexa-style bill with B.S. date and amount in words, daily close/open, Zunkiree Pharma branding) in the local ERPNext, with `TEST-` data and a way back.

**Architecture:** Same pattern as purchasing: custom fields, property setters, one print format, roles and settings made by one re-runnable script `scripts/setup_selling.py` that logs every record in `scripts/selling_manifest.json`; `scripts/undo_selling.py` removes exactly those; `scripts/verify_selling.py` holds the tests. Because the POS screen is a pre-built bundle in the Docker image, the POS changes are one patched copy of that bundle, mounted over the original in both the backend and frontend containers with a compose override file (survives container recreation), applied and checked by `scripts/apply_pos_patch.py`. No Server Scripts (stay off); no custom app unless Task 7 proves it is needed (then ask the user first).

**Tech Stack:** ERPNext v16.61.0 (compose project `pharma-erp`, containers `pharma-erp-backend-1`, `pharma-erp-frontend-1`), REST helper `scripts/erp.py`, Python 3 stdlib, Jinja print format, run with `python3 -I`.

**Spec:** `docs/superpowers/specs/2026-12-03-selling-pos-design.md` (approved 2026-12-03).

## Global Constraints
- Test records start with `TEST-`. No real emails or personal data. Local test logins only (password set in .env (TEST_USER_PASSWORD), @example.com; Administrator, password set in .env).
- Never touch `../pharmacy-inventory` or the production VPS. No `git init`. Nothing on Plane (user instruction).
- Ask before anything destructive or irreversible (deleting volumes, `colima delete`, `docker system prune -a`, deleting data). Back up before Task 1 changes anything.
- Server Scripts stay off. Self-approval stays ON for tests (must be OFF for real use; note it in the handoff).
- Bill prints Item Name only, never Item Code. Selling price = MRP with VAT 13% inside ("Included in Print Rate"). Rounding to whole rupee, shown on its own line.
- Bill layout is the InvenTree bill in `temp-ss/Screenshot 2026-12-03 at 07.35.03.png` plus one "VAT 13%" row, a Remark line, a Prescribed by line, and Paid/Balance rows on credit bills only.
- App name `Zunkiree Pharma`, logo a "+" sign; both live as two values in `scripts/brand.json`.
- Check `df -h /System/Volumes/Data` before Task 0 and Task 12; stop if under 3 GB free.

## Reference scenarios (used by tests)
- **S1 (VAT inside):** medicine `TEST-PARA-500`, MRP 100, qty 1 -> net amount 100.00, VAT 11.50 (100 x 13 / 113), rounding 0.00.
- **S2 (batch order):** two batches with stock, earlier expiry has 1 unit, later has plenty; sell 3 -> 1 from earlier, 2 from later.
- **S3 (credit):** customer `TEST-Credit Co` (company), limit 500, sale of 600 on credit -> blocked; sale of 300 unpaid -> saved, status Unpaid; later payment of 300 -> Paid.
- **Dates:** 02-11-2026 = 2083/07/16; 03-12-2026 = 2083/08/17.

## Review Focus (each has a test in the task named)
- Sale with no customer picked on a cash sale uses Walk-in and prints no customer lines (Task 3).
- Credit sale with Walk-in or with a customer lacking phone is refused (Task 4).
- A date outside the B.S. table prints blank, never a wrong date (Task 7).
- Net amount with paise, zero, and lakh/crore values read correctly in words (Task 7).
- The patched bundle disappears after `docker compose up --force-recreate` or an image update: the verify test fails and says how to re-apply (Task 1).

---

### Task 0: Safety net
**Files:** Create `scripts/selling_manifest.json` (`{"created": []}`), `scripts/undo_selling.py` (copy the pattern of `undo_purchasing.py`), `notes/05-selling-build.md`; backup folder `~/pharma-erp-backups/2026-12-03-before-selling/`.
- [ ] Check disk (`df -h /System/Volumes/Data`, over 3 GB free).
- [ ] Back up the site database and files the same way the purchasing backup was made (look at `~/pharma-erp-backups/2026-12-02-before-purchasing/`); list the files with sizes.
- [ ] Copy `frappe_docker/pwd.yml` into the backup folder.
- [ ] Create the ledger with the first line and the backup path.
Verify: backup folder lists a database dump; `python3 -I scripts/undo_selling.py` on an empty manifest exits 0.

### Task 1: SPIKE, POS patch mechanism (gate: stop and ask the user if this fails)
**Files:** Create `scripts/pos_patch/point-of-sale.bundle.patched.js`, `scripts/apply_pos_patch.py`, `frappe_docker/pos-patch.override.yml`; Test in `scripts/verify_selling.py` (create it, same helper style as `verify_purchasing.py`).
**Interfaces:** Produces `apply_pos_patch.py` with `apply()` and `is_applied() -> bool`; Task 5 and 6 add their changes to the same patched file.
- [ ] Find the built bundle in the backend and frontend containers (`assets/erpnext/dist/js/point-of-sale.bundle.<hash>.js`, listed in `assets/assets.json`). Record both paths in the ledger; check that the frontend container serves its own copy.
- [ ] Copy the bundle out; in the copy, make the Remark box write what staff type into the invoice's remarks (the control is created in `toggle_remarks_control`, source `pos_payment.js:482`; set the form's `remarks` on change). Keep a marker comment `/* ZUNKIREE-POS-PATCH v1 */`.
- [ ] Write the override file mounting the patched file read-only over the original path in both containers. Apply with `docker compose --env-file .env -p pharma-erp -f frappe_docker/pwd.yml -f frappe_docker/pos-patch.override.yml up -d` (ask the user before recreating containers; say it keeps the data).
- [ ] Test `test_patch_marker_served`: fetch the bundle from `http://127.0.0.1:8080/assets/...` and assert the marker is present. `test_patch_survives_recreate`: recreate with the override, assert again. `test_patch_missing_fails`: run `is_applied()` against the plain compose file and assert it returns False with a message naming the override file.
- [ ] Browser check with the user (their browser, one step at a time): open POS, add an item, type a remark, pay Cash, Complete Order; then read the saved invoice by API and assert `remarks` equals the typed text. Hard-refresh the browser first (cache).
- [ ] Also test on POS that an unpaid/part-paid sale and the credit-limit check work (record the result; Task 4 depends on it).
- If the mount or the bundle approach fails, write the options and cost in the ledger and ask the user; do not continue.
Verify: `python3 -I scripts/verify_selling.py` patch tests pass; invoice remarks saved.

### Task 2: VAT inside MRP and selling prices
**Files:** Create `scripts/setup_selling.py` (helpers copied from `setup_purchasing.py`: `ensure_custom_field`, `ensure_property`, `ensure_doc`, `manifest_add`, `manifest_restore`; manifest path `selling_manifest.json`); Modify `scripts/verify_selling.py`.
**Interfaces:** Produces `setup_vat_inside()`, `setup_selling_prices()`; the price report from Task 10 reads the Item Price list "Standard Selling".
- [ ] Test `test_vat_inside_s1`: create a POS sale by API for scenario S1 and assert net 100.00, tax 11.50, grand total 100.00 (fails first: tax is added on top).
- [ ] `setup_vat_inside()`: set the sales tax row on template `Nepal Tax - TP` to Included in Print Rate (restorable via manifest). Re-run the test.
- [ ] Find where the receipt stores MRP (`custom_mrp_piece` on Purchase Receipt Item) and which batch it belongs to. Write `setup_selling_prices()`: for every medicine, the price in "Standard Selling" = `custom_mrp_piece` of the most recently received batch (by posting date and time); items with no MRP get no price. Re-runnable.
- [ ] Test `test_price_from_latest_receipt`: two receipts of one item with MRP 4 then 5, run setup, assert price 5. Test `test_older_batch_higher_mrp_warns`: assert the Task 10 report lists an item whose older batch in stock has a higher MRP than the price.
Verify: tests pass; browser (user) shows the POS cart total equal to the MRP.

### Task 3: Customers and Walk-in
**Files:** Modify `scripts/setup_selling.py`, `scripts/verify_selling.py`.
**Interfaces:** Produces `setup_customer_fields()`: custom fields on Customer `custom_contact_person`, `custom_pan_vat`; Customer kind uses ERPNext's `customer_type` (Individual/Company); customer `Walk-in`; POS profile `TEST-Counter-1` default customer = Walk-in.
- [ ] Test `test_walkin_default`: a cash POS sale with no customer saved against Walk-in; the printed bill (Task 8) has no Name/Add/Contact lines (assert after Task 8).
- [ ] Implement fields and Walk-in; company customers show contact person and PAN/VAT; individuals do not.
Verify: tests pass; browser: add a new customer from POS and see the fields.

### Task 4: Credit
**Files:** Modify `scripts/setup_selling.py`, `scripts/verify_selling.py`.
**Interfaces:** Produces role `Credit Manager` (no users), Company default credit limit and default credit period set from `scripts/brand.json`-style config block `CREDIT = {"limit": 500, "days": 30}` at the top of `setup_selling.py`.
- [ ] Tests for S3 as separate tests: `test_credit_blocked_over_limit`, `test_credit_unpaid_saved`, `test_payment_marks_paid`, `test_credit_needs_phone_and_not_walkin` (a credit sale for Walk-in, or for a customer with no phone, is refused: use a Customer validation made with a Client Script on Sales Invoice and the POS patch; if neither can enforce it, record the gap and ask the user).
- [ ] Implement: Company default credit limit; default payment terms (credit days); POS profile allows partial payment; permissions so only Administrator and role `Credit Manager` can edit credit limit and bypass the limit (Accounts Settings bypass role).
- [ ] Test `test_credit_manager_role`: add role to `test-staff`, assert it may edit the limit; remove, assert it may not.
Verify: all credit tests pass.

### Task 5: Doctor and Prescribed by
**Files:** Modify `scripts/setup_selling.py`, `scripts/pos_patch/point-of-sale.bundle.patched.js`, `scripts/verify_selling.py`.
**Interfaces:** Produces doctype `Doctor` (fields `doctor_name`, `nmc_no` optional; anyone with Sales User role can create), Custom Field `Sales Invoice-custom_prescribed_by` (Link to Doctor, optional); Task 8 prints them.
- [ ] Test `test_doctor_saved_on_pos_sale`: create doctor `TEST-Dr Sharma`, sale with the field set, read it back; `test_doctor_blank_ok`.
- [ ] Create the doctype and field. Extend the patch: a Link control labelled "Prescribed by" next to the Remark box that sets the field and offers "Create new" (add via the quick-entry dialog). Bump the marker to v2; the test for the marker checks v2.
- [ ] Browser check with the user: pick a doctor, add a new doctor, sale saved.

### Task 6: Return policy, branch, dispensed by
**Files:** Modify `scripts/setup_selling.py`, `scripts/verify_selling.py`.
- [ ] Return policy: one Terms and Conditions record `TEST-Return Policy` with the sample wording (15 days, original bill, cold-chain not returnable); set as the POS profile default terms (`tc_name`).
- [ ] Branch: custom field `custom_branch_name` on POS Profile (value "Main Branch"); the bill reads it.
- [ ] Test `test_policy_on_sale`: a POS sale carries the policy text in `terms`.

### Task 7: B.S. date and amount in words (Jinja)
**Files:** Create `scripts/print/bs_macros.html` (Jinja macros `bs_date(d)` and `words(amount)`), `scripts/bs_table.json` (month lengths per B.S. year, source recorded); Test in `scripts/verify_selling.py`.
**Interfaces:** Produces macros used by Task 8. Rendering test helper `render(invoice_name) -> str` using the whitelisted `frappe.www.printview.get_html_and_style` through the API.
- [ ] Build `bs_table.json` for 2080-2095 B.S. with anchor 1 Baisakh 2000 B.S. = 13 Apr 1943. Check the table against two independent sources; record both in the ledger. If two sources disagree, ask the user.
- [ ] Tests (written first): the two sample dates; last day of a B.S. year and 1 Baisakh; a date before 2080 and after the table prints blank. `words`: 0, 1, 99, 100, 1,000, 99,999, 1,00,000, 1,25,000, 1,00,00,000, 192.00, 192.50 ("RUPEES ONE HUNDRED NINETY TWO AND FIFTY PAISA ONLY."). Check first whether ERPNext's own `money_in_words` already gives lakh/crore when the number format is Indian; use it if it passes the tests.
- [ ] Implement the macros in Jinja only (no Server Script). If Jinja cannot express the conversion, stop and ask the user: options are a small JavaScript block in the print format or a custom app.
Verify: tests pass through the render helper.

### Task 8: The bill (print format)
**Files:** Create `scripts/print/sales_bill.html` (imports Task 7 macros), `scripts/print_format.py` (loads it as Print Format `Zunkiree Bill`, default for Sales Invoice and the POS print).
- [ ] Build the layout per spec section 6. Company fields: address, DDA No, PAN, phone read from the Company record (create custom field for DDA if missing; set TEST- placeholder values; real values later from the user).
- [ ] Tests on the rendered HTML (`render(...)`): contains Item Name and not Item Code; contains "VAT 13%" row with 11.50 for S1; contains no Name/Add/Contact for Walk-in; contains the doctor line only when set; Remark line only when typed; policy text present; "CUSTOMER COPY", "E. & O. E.", Dispensed By, Printed, Received By present; credit sale shows Paid and Balance, cash sale does not; B.S. and A.D. dates correct.
- [ ] Browser check with the user: Print on a real test bill; compare with the InvenTree bill; fix only what differs.

### Task 9: Daily close and open
**Files:** Modify `scripts/setup_selling.py`, `scripts/verify_selling.py`; Create `docs/pos-daily-routine.md` (plain-words steps for staff).
- [ ] Test `test_old_session_blocks_and_new_session_works`: reproduce "Outdated POS Opening Entry", close with a POS Closing Entry, open a new Opening Entry, sale works.
- [ ] Try to make the message plainer (a Translation record on that message). If it cannot be changed without code, record it as a ruling and cover it in the routine document instead.
- [ ] Add a POS Closing Entry shortcut to the Selling sidebar (Custom Sidebar; do not edit the standard one).

### Task 10: Reports
**Files:** Modify `scripts/setup_selling.py`.
- [ ] Two query reports: "Medicines with no selling price" (price missing or 0) and "MRP mismatch" (older batch in stock with a higher MRP than the price). Tests from Task 2 use them.
- [ ] (added after Task 2 review) Report "MRP drift": medicines whose newest receipt MRP differs from the Standard Selling price (`setup_selling_prices()` never overwrites an existing price, so drift is expected and must be visible). Build on `latest_mrp_prices()` / `receipt_rows()` in `setup_selling.py`; "MRP mismatch" reuses `mrp_warnings()`. The business rule (who updates prices, how often) is a decision for the user, raised by the lead.

### Task 11: Branding (Zunkiree Pharma)
**Files:** Create `scripts/brand.json` (`{"name": "Zunkiree Pharma", "logo": "assets/logo-plus.svg"}`), `assets/logo-plus.svg`, `scripts/setup_branding.py`; the manifest records each setting changed with its old value.
- [ ] Try Desktop Settings Page = "Desktop Icons"; hide the Framework tile; rename the ERPNext tile to the brand name with the logo; set app name and logo in Navbar/System/Website Settings; hide the Help menu entries (set `hidden`); login page logo and text. Show the user each change in their browser before keeping it; revert what looks wrong.
- [ ] Click-through list of every main screen for leftover "ERPNext" or "Frappe" text; record what remains in the ledger (do not promise zero).
- [ ] Test `test_brand_values`: settings equal the values in `brand.json`; changing the file and re-running changes them.

### Task 12: Final verification and handoff
- [ ] Run `python3 -I scripts/verify_selling.py` and `python3 -I scripts/verify_purchasing.py`; both pass (80/80 for purchasing).
- [ ] Walk-through with the user, one step at a time: cash sale with remark and doctor, credit sale and later payment, print, close and open.
- [ ] Update `HANDOFF.md` (what was built, patch mount, open items: self-approval OFF, Shop Admin System Manager, accountant questions, VAT-exempt medicines, real bank accounts, customer returns, expiry write-off).
- [ ] Final self-review against the spec sections 2 to 12; list gaps in the ledger. Disk check.
