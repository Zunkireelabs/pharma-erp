# Purchasing Build Plan (v2)

> **For the executor:** use superpowers:executing-plans, done natively (project rule: no subagents). Not a git repo, so there are no commits. The ledger is `notes/04-purchasing-build.md`: append one line per finished task (`Task N: complete, <test command> -> <result>`) and one `Ruling:` line for every deviation from this plan. Steps use checkboxes.

**Goal:** Build the approved purchasing flow (Order, approval, Receipt, Invoice, approval, Payment) in the local ERPNext, with `TEST-` data, safely and with a way back.

**Architecture:** Only custom fields, property setters, workflows, notifications, one client script and two query reports. No Server Scripts (switched off, stays off). Everything is created by one re-runnable script `scripts/setup_purchasing.py`, which writes every record it makes into `scripts/purchasing_manifest.json`. `scripts/undo_purchasing.py` reads that manifest and removes exactly those records. `scripts/verify_purchasing.py` holds the tests.

**Tech Stack:** ERPNext v16.61.0 (compose project `pharma-erp`, backend container `pharma-erp-backend-1`), REST helper `scripts/erp.py`, Python 3 stdlib, run with `python3 -I`.

**Spec:** `docs/2026-12-02-purchasing-design.md` (approved 2026-12-02). Mockup: `docs/mockups/purchasing-mockups.html`.

## Global Constraints
- Test records start with `TEST-`. Nothing real: no real emails or personal data. Local test logins only.
- Never touch `../pharmacy-inventory` or the production VPS. No `git init`. Nothing on Plane (user instruction).
- Ask before deleting anything: receipt MAT-PRE-2026-00006, journal ACC-JV-2026-00002, volumes, `colima delete`, `docker system prune -a`.
- Keep the zero-access Custom DocPerm on Material Request (role Maintenance User) and Custom Sidebar `m0usi9vtck`, `m0vafl6fgh`.
- Server Scripts stay off. Self-approval stays ON for tests (must be OFF for real use; note it in the handoff).
- Receipt table has exactly 7 columns: generic name, batch no., expiry date, purchase qty, rate, amount, accepted warehouse. Everything else is in the row pop-up.
- Bonus cost: paid amount spread over paid + bonus units. Stock goes up by paid + bonus, once, on the receipt only.
- Bill discount is typed on the receipt and copied to the invoice. Issued documents are cancelled, never deleted.
- Drive a browser (`agent-browser`) only when the user asks; close it afterwards. Screens needing a human eye are listed in Task 9.
- Check `df -h /System/Volumes/Data` before Task 0 and Task 9; stop if under 3 GB free.

## Reference scenario "S" (used by every test)
Supplier `TEST-Supplier`, item `TEST-ITEM-A` (generic name "Tab Paracetamol 500 mg"), paid qty 100, bonus qty 10, bill rate Rs8.00, bill discount Rs100.00, VAT 13%.
Expected: total received 110; spread rate 7.2727 (800 / 110); amount 800.00; net total 700.00; VAT 91.00; grand total 791.00; stock +110; stock value 700.00.

## Review Focus (each has a test in the task named)
- Bonus blank or 0 -> rate equals bill rate, no divide-by-zero (Task 3).
- Paid + bonus does not equal qty, because a record was made without the browser script -> flagged by the mismatch report (Task 3).
- Same batch code typed for two different medicines (Task 1).
- Partial delivery: PO 100, receipts of 60 and 40, an invoice from each; PO ends "Completed" (Task 9).
- Invoice made from a receipt must not add stock again (Task 6).
- Expiry return = No gives no alert; Yes with 3 months gives it at expiry minus 3 months (Task 7).

---

### Task 0: Safety net (backup, manifest, undo)
**Files:** Create `scripts/undo_purchasing.py`, `scripts/purchasing_manifest.json` (starts `{"created": []}`); Modify `notes/04-purchasing-build.md` (create).
**Interfaces:** Produces `manifest_add(doctype: str, name: str) -> None` (in `setup_purchasing.py`, appends to the manifest) and `undo_purchasing.py` (deletes manifest entries newest-first; for Property Setters and Custom Fields this restores standard behaviour).
- [ ] Step 1: Find the site name (`docker exec pharma-erp-backend-1 ls /home/frappe/frappe-bench/sites`; the folder that is not `assets`). Run `docker exec pharma-erp-backend-1 bench --site <site> backup --with-files`. Expected: three files listed (database, public files, private files). Copy them to `~/pharma-erp-backups/2026-12-02-before-purchasing/` and write the path in `notes/04`.
- [ ] Step 2: Check free disk is over 3 GB after the copy. Expected: yes.
- [ ] Step 3: Write `undo_purchasing.py` and test it on a throw-away Custom Field `custom_test_undo` on Supplier: create via the helper, add to manifest, run undo, assert the field is gone (`GET /api/resource/Custom Field/Supplier-custom_test_undo` returns 404). Expected: PASS.
- [ ] Step 4: Write the restore recipe in `notes/04` (restore from the backup with `bench --site <site> restore <sql.gz>`; ask the user first, it overwrites data).

### Task 1: Learn how ERPNext v16 handles batch and expiry on a receipt (spike)
**Files:** Create `scripts/verify_purchasing.py` (with `check(name: str, ok: bool, detail: str = "") -> bool`, prints PASS/FAIL); Modify `notes/04`.
Known from the source: Purchase Receipt Item has `batch_no`, `use_serial_batch_fields`, `serial_and_batch_bundle`; the expiry date lives on the Batch, not on the row.
- [ ] Step 1: Create `TEST-ITEM-A` and `TEST-ITEM-B` (stock item, has batch no, create new batch = on, has expiry date = on, shelf life 365 days, stock UOM Nos).
- [ ] Step 2: Make a draft receipt (no PO) with row field `use_serial_batch_fields=1`, `batch_no="TEST-B-1"` for item A, qty 100, rate 8. Submit. Check: submit works; a Batch `TEST-B-1` exists; stock +100. Record the exact outcome. If refused, record the message.
- [ ] Step 3: Work out how the expiry date gets onto the Batch when the batch is created from a receipt. Try (a) the row has no expiry field, so the Batch gets today + shelf life; (b) create the Batch first with `expiry_date`, then select it on the row. Choose the way that lets staff type an expiry date on the receipt row. Record the winner as the **Batch method** in `notes/04`. Rule: if neither works from the row, add row field `custom_expiry_date` and make the Batch's expiry date fill from it by `fetch_from`-style mapping on a Client Script (browser), with the mismatch report in Task 3 as the guard.
- [ ] Step 4: Make a second receipt with batch code `TEST-B-1` on item B. Record accepted or refused. If refused, the instruction to staff becomes "batch code is per medicine, type brand code first" and the user is told.
- [ ] Step 5: Test: `test_batch_typed_new` (Step 2 outcome), `test_same_batch_two_items` (Step 4 outcome). Expected: both run and the result is written down, whichever way it goes.

### Task 2: Custom fields and the 7-column table
**Files:** Create `scripts/setup_purchasing.py` with `ensure_custom_field(doctype: str, fieldname: str, **props) -> None` and `ensure_property(doctype: str, field: str, prop: str, value) -> None` (both idempotent, both call `manifest_add`).
**Interfaces (all names `custom_...`):**
- Supplier: `custom_dda_no` (Data). On PO, PR, PI: `custom_supplier_dda_no` (Data, read-only, `fetch_from = supplier.custom_dda_no`).
- Item: `custom_generic_name` (Data), `custom_shelf_no` (Data), `custom_expiry_return` (Check), `custom_return_months` (Int, default 3).
- Row doctypes Purchase Order Item, Purchase Receipt Item, Purchase Invoice Item: `custom_generic_name` (fetch from item), `custom_paid_qty` (Float), `custom_bonus_qty` (Float, default 0), `custom_bill_rate` (Currency), `custom_shelf_no`, `custom_expiry_return`, `custom_return_months`, `custom_mrp_strip` (Currency), `custom_mrp_piece` (Currency, read-only). Plus `custom_batch_code` (Data, what staff type) and `custom_expiry_date` (Date) (Task 1 ruling: a typed new batch is refused, so a browser script creates the Batch named `<item code>-<code>`; `batch_no` is filled by it). The mismatch report (Task 3) also lists rows with a batch code but no batch.
- [ ] Step 1: In `verify_purchasing.py` write `test_fields_exist` (every field above on its doctype) and `test_receipt_grid`: the Purchase Receipt Item columns shown in the grid are exactly `custom_generic_name, custom_batch_code, custom_expiry_date, custom_paid_qty, custom_bill_rate, amount, warehouse`. Run. Expected: FAIL (fields missing).
- [ ] Step 2: Implement the fields; set `in_list_view` to 1 for the 7 and 0 for item code, received/accepted/rejected qty and standard `rate`; make standard `qty` and `rate` read-only on the row (so only the formula changes them); set `use_serial_batch_fields` default 1. Run setup, then verify. Expected: PASS.
- [ ] Step 3: Invoice and order grids: on Purchase Invoice Item show `custom_paid_qty`, `custom_bonus_qty`, `custom_bill_rate` in the grid beside amount, so accounts can match the paper bill (Rs8.00, bonus 10), not only the spread rate. Test `test_invoice_grid_shows_bill_rate`. Expected: PASS.

### Task 3: Bonus spread, with a safety report
**Files:** Modify `scripts/setup_purchasing.py` (Client Script `TEST-Purchase bonus` for the three row doctypes; Query Report `TEST-Bonus Mismatch`).
**Interfaces:** Row rule: `qty = custom_paid_qty + custom_bonus_qty`; `rate = custom_paid_qty * custom_bill_rate / qty` when qty > 0, else `custom_bill_rate`; `custom_mrp_piece = custom_mrp_strip / conversion_factor` (0 if blank). Report `TEST-Bonus Mismatch` lists rows in PO, PR, PI where `qty != custom_paid_qty + custom_bonus_qty` or `abs(qty * rate - custom_paid_qty * custom_bill_rate) > 0.01`.
- [ ] Step 1: Tests. `test_bonus_scenario_S`: create receipt row with `custom_paid_qty=100, custom_bonus_qty=10, custom_bill_rate=8, qty=110, rate=7.2727`; assert amount rounds to 800.00 and the mismatch report is empty for it. `test_bonus_zero`: bonus 0, qty 100, rate 8 -> amount 800, mismatch empty. `test_bonus_mismatch_detected`: row with qty 105 but paid 100 + bonus 10 -> report lists it. Run. Expected: FAIL (report missing).
- [ ] Step 2: Implement the report (SQL) and the client script (JavaScript, runs in the browser, not a Server Script). Run verify. Expected: PASS.
- [ ] Step 3: Browser check by the user, 1 line: open a new receipt, type paid 100, bonus 10, bill rate 8; the row must show qty 110, rate 7.27, amount 800. Record the answer in `notes/04`. If wrong, fix the script and ask again.

### Task 4: Roles, users and the two approval workflows
**Files:** Modify `scripts/setup_purchasing.py`.
**Interfaces:** Roles `Purchase Approver` (exists), `Accounts Approver` (new). Workflow `TEST-Purchase Order Approval` on Purchase Order and `TEST-Purchase Invoice Approval` on Purchase Invoice, both Draft -> Pending Approval -> Approved / Rejected; submit allowed only from Approved. Old workflow `TEST-Purchase Receipt Approval` set inactive (kept). Users `TEST-approver@example.com` (Purchase Approver) and `TEST-accounts@example.com` (Accounts Approver, Accounts User), password stored only as already done for the other test logins.
- [ ] Step 1: Tests: `test_one_active_workflow_each` (exactly one active on PO and PI, none on PR); `test_po_cannot_submit_from_draft` (submitting a Draft PO by API fails with a workflow message); `test_approver_moves_po` (the approver moves Pending Approval -> Approved). Run. Expected: FAIL.
- [ ] Step 2: Implement; run verify. Expected: PASS. Leave MAT-PRE-2026-00006 alone (ask before deleting).

### Task 5: Make the discount reach the invoice
**Files:** Modify `scripts/setup_purchasing.py` if needed.
Known: the receipt has `discount_amount`; whether the standard receipt-to-invoice mapper copies it is not yet proven.
- [ ] Step 1: Test `test_discount_copies_to_invoice`: scenario S receipt with `discount_amount=100` (apply discount on Net Total), submit, make the invoice with `erpnext.stock.doctype.purchase_receipt.purchase_receipt.make_purchase_invoice`. Assert invoice `discount_amount == 100`, net total 700.00, VAT 91.00, grand total 791.00. Run. Expected: PASS if it copies, FAIL if not.
- [ ] Step 2: If it fails, add the copy with a Client Script on Purchase Invoice (browser) and a rule in the mismatch report comparing receipt and invoice discount; re-run. Record in `notes/04`.

### Task 6: Hide Update Stock; one stock increase only
**Files:** Modify `scripts/setup_purchasing.py`.
- [ ] Step 1: Test `test_no_double_stock`: PO, receipt of scenario S, invoice made from the receipt, submitted. Assert invoice `update_stock == 0`, bin stock of item A is 110 (not 220), stock ledger has exactly one entry for the receipt. Also assert Property Setter `update_stock` hidden = 1 and default = 0. Run. Expected: FAIL (field still visible).
- [ ] Step 2: Property Setters on Purchase Invoice: `update_stock` default 0, hidden 1. Run verify. Expected: PASS.

### Task 7: Reminder and expiry-return alert
**Files:** Modify `scripts/setup_purchasing.py`.
- [ ] Step 1: Notification `TEST-Goods received, bill pending` on Purchase Receipt submit, to role Accounts Approver. Test `test_receipt_reminder`: submit a receipt, assert one new Notification Log for `TEST-accounts@example.com`. Run before and after. Expected: FAIL then PASS.
- [ ] Step 2: Query Report `TEST-Expiry Return Due` (SQL: Purchase Receipt Item joined to its Batch): rows where `custom_expiry_return = 1` and today >= expiry date minus `custom_return_months` months and stock remains. Tests: batch A expiring in 60 days with months 3 -> listed; batch B expiring in 400 days with months 3 -> not listed; batch C expiring in 60 days with Expiry return No -> not listed. Run. Expected: FAIL then PASS.
- [ ] Step 3: Notification `TEST-Expiry return due (90 days)`: Days Before 90 on Batch `expiry_date`, to role Purchase Approver (the default; the per-line months version is the report). Tell the user plainly that the daily alert uses 90 days and the report uses each line's months. Record in `notes/04`.

### Task 8: Payment modes
**Files:** Modify `scripts/setup_purchasing.py`.
- [ ] Step 1: Test `test_payment_modes`: modes Cash, Cheque, Bank Transfer, Mobile Banking, E-wallet each exist and have a default account for company Test Pharmacy (Cash -> cash box; Cheque, Bank Transfer, Mobile Banking -> `TEST-Bank - TP`; E-wallet -> `TEST-Wallet - TP`, create if missing). Run. Expected: FAIL for missing ones, then PASS.
- [ ] Step 2: In `notes/04` list what the owner must supply: real bank accounts and which e-wallets.

### Task 9: End-to-end run and hand-over
**Files:** Modify `notes/04`, `HANDOFF.md`, `README.md` checklist if it mentions purchasing.
- [ ] Step 1: Run PUR-ORD-2026-00002 (100 x Rs5 + VAT, existing) through the chain using scenario S numbers where they apply: submit and approve the PO; receipt of 60 (bonus 6); second receipt of 40 (bonus 4); invoice from each; accounts approval by `TEST-accounts@example.com`; payment entry by Bank Transfer. Assert: stock 110 in total; PO status Completed; each invoice VAT 13%; GL entries balance (debits = credits); no row in `TEST-Bonus Mismatch`.
- [ ] Step 2: Final read-through of the whole run against the spec's Goals and Anti-goals (stock added twice, retyped details, deletable documents). Write each as PASS/FAIL in `notes/04`.
- [ ] Step 3: Ask the user to look at: PO, receipt table (7 columns), the row pop-up, the invoice with bill rate and bonus, and the two reports. Ask before deleting MAT-PRE-2026-00006 and ACC-JV-2026-00002.
- [ ] Step 4: Update `HANDOFF.md` (what is built, the manifest and undo, the backup path, open work: Shop Admin System Manager hole, POS and VAT check, VAT Input/Output split, accountant questions, self-approval must be OFF for real use).
- [ ] Step 5: Run the whole `verify_purchasing.py`. Expected: every check PASS; paste the tail into `notes/04`.

## Self-review
- Spec coverage: field map (2), 7-column receipt and pop-up (2), bonus spread (3), approvals and retiring the old workflow (4), discount on receipt (5), no double stock (6), reminder and expiry return (7), payment modes (8), whole flow and anti-goals (9), safety (0). Revalidate is dropped per the spec.
- Known unknowns, each with a decision rule: batch method and expiry (Task 1), discount copy (Task 5), alert by months (Task 7).
- Types and names checked: `custom_paid_qty`, `custom_bonus_qty`, `custom_bill_rate` are used the same way in Tasks 2, 3, 5, 6 and 9.
