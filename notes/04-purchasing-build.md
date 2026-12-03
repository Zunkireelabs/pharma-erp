# 04 Purchasing build ledger (plan: docs/superpowers/plans/2026-12-02-purchasing-build.md)

Site name: `frontend`. Backup before building: `~/pharma-erp-backups/2026-12-02-before-purchasing/` (database, files, config).
Undo: `python3 -I scripts/undo_purchasing.py` removes every record listed in `scripts/purchasing_manifest.json`.
Restore whole site (overwrites data, ask the user first): `docker exec pharma-erp-backend-1 bench --site frontend restore <sql.gz>`.

## Ledger
Task 0: complete, python3 -I scripts/verify_purchasing.py -> 2/2 passed (backup 1.1 MB db, undo tested on a throw-away field)
Task 1: complete, python3 -I scripts/verify_purchasing.py -> 5/5 passed
  Finding 1: a NEW batch typed on a receipt row is refused ("Could not find Batch No", 417), even with Create New Batch on.
  Finding 2: a Batch created first (with expiry_date) can be picked on the row; receipt MAT-PRE-2026-00007 (TEST-ITEM-A, 100 x Rs8, batch TEST-B-1, expiry 2027-06-30) submitted, stock 100.
  Finding 3: Batch IDs are unique across ALL medicines (same code on item B gave a duplicate error).
  Ruling: Batch method = Client Script creates the Batch when staff type a batch code and expiry on the row, with batch name = "<item code>-<typed code>" so two medicines can share a supplier code without clashing. Row fields `custom_batch_code` and `custom_expiry_date` are added and shown in the table; `batch_no` is filled by the script. Cost if wrong: the script is browser-only, so the mismatch report also lists rows with a batch code but no batch.
  Test data left: items TEST-ITEM-A / TEST-ITEM-B, batch TEST-B-1, receipt MAT-PRE-2026-00007.
Task 2: complete, python3 -I scripts/verify_purchasing.py -> 16/16 passed
  Ruling: first table column = Item link; Item's title field set to custom_generic_name (Property Setters on Item: title_field, show_title_field_in_link, search_fields) so the picker shows/searches the generic name — user to confirm visually in Task 9. Cost if wrong: remove those 3 setters (undo script) and show item code instead.
  Ruling: bonus/paid/bill-rate fields only on Purchase Receipt Item and Purchase Invoice Item, not on the PO row (a partial receipt would copy wrong paid/bonus from the PO). PO row gets only generic name. Cost if wrong: purchaser cannot enter bonus at order time (not asked for).
  Ruling: invoice table also shows batch and expiry (extra columns, helps accounts compare the bill). Cost: wider invoice table.
  Setup is re-runnable: python3 -I scripts/setup_purchasing.py
Task 3: server side complete, python3 -I scripts/verify_purchasing.py -> 20/20 passed. BROWSER CHECK PENDING (asked in Task 9): new receipt, type batch code B-1, expiry, paid 100, bonus 10, rate 8 -> expect qty 110, rate 7.2727, amount 800.00, batch auto-created as <item code>-B-1.
  Finding: at 2-decimal rate precision 110 x 7.27 = 799.70, not 800. Ruling: Property Setters set precision 4 on rate-type fields of Purchase Receipt Item and Purchase Invoice Item. Verified amount = 800.00.
  Ruling: MRP per piece = MRP per strip / new Item field `custom_pieces_per_strip` (default 1). The design said "unit conversion" but gave no pieces-per-strip source; a plain field is simplest. Cost if wrong: owner may prefer ERPNext UOM conversion.
  Ruling: mismatch report only judges rows where custom_paid_qty is not NULL (old documents made before the fields existed are ignored). Cost if wrong: a new row saved with paid qty blank shows as 0, which IS listed.
  Client Scripts created: "TEST-Purchase Receipt bonus" (bonus, MRP, batch creation) and "TEST-Purchase Invoice bonus" (bonus, MRP).
Task 4: complete, python3 -I scripts/verify_purchasing.py -> 25/25 passed
  Roles/users: new role Accounts Approver; users test-approver@example.com and test-accounts@example.com (password set in .env (TEST_USER_PASSWORD), local test only).
  Workflows: TEST-Purchase Order Approval, TEST-Purchase Invoice Approval (Draft -> Pending Approval -> Approved/Rejected, Approved = submit). Old TEST-Purchase Receipt Approval set inactive (undo restores it). Self-approval ON for tests (must be OFF for real use).
  Finding: a workflow only controls the buttons. A user who holds the Submit permission can submit a Draft PO directly (API) and skip approval; Administrator too. Ruling: Submit permission moved to the approver roles only (Custom DocPerm on Purchase Order and Purchase Invoice; Purchase Manager/User and Accounts Manager/User lose submit). Undo: reset permissions (done by undo script). Cost if wrong: purchasers/accounts cannot submit by themselves, only via the approval step, which is the design. Administrator still bypasses (cannot be fixed).
  Test mess: my scratch POs PUR-ORD-2026-00005, -00006, -00008, -00009 (titles TEST-verify-draft*) were submitted by mistake before the permission fix; they are submitted (cannot be deleted, only cancelled). ASK THE USER before cancelling. PUR-ORD-2026-00007 (TEST-verify-approved) is the permanent approval test record. PUR-ORD-2026-00003/00004 were already there (not mine).
Task 5: complete, python3 -I scripts/verify_purchasing.py -> 29/29 passed
  Result: the standard receipt->invoice mapper DOES copy the bill discount (Rs100) and the custom paid/bonus/bill-rate fields. No fallback needed.
  Finding 1: a receipt of 110 against a PO of 100 (bonus units) is blocked on submit (OverAllowanceError). Ruling: Stock Settings "Over Receipt/Delivery Allowance" = 25% (undo restores 0). Cost if wrong: paid units over the order are also allowed up to 25%; the mismatch report does not catch that (minor, deferred).
  Finding 2: on a receipt made from a PO, ERPNext forced rate back to the PO rate (8.00) so amount became 880 not 800. Cause: Buying Settings "Maintain same rate throughout the purchase cycle". Ruling: set to OFF (undo restores). Browser script also resets discount, margin and price-list rate. Cost if wrong: rates can differ from the PO (needed for bonus spread).
  Mess from my mistake: receipt MAT-PRE-2026-00008 (wrong amount 880) was submitted by my test helper and then CANCELLED by me (my own scratch record). The helper now checks totals before submitting.
  Good record: MAT-PRE-2026-00009 = scenario S receipt against PUR-ORD-2026-00010 (110 units, net 700, VAT 91, grand 791), submitted. Stock of TEST-ITEM-A is now 210 (100 from MAT-PRE-2026-00007 + 110).
  Update Stock hidden and default off on Purchase Invoice. Invoice ACC-PINV-2026-00006 (from receipt MAT-PRE-2026-00009, bill TEST-INV-8841, net 700, VAT 91, grand 791) approved by test-accounts; 0 stock entries from the invoice, +110 from the receipt.
Task 6: complete, python3 -I scripts/verify_purchasing.py -> 32/32 passed (at that point)
  Update Stock hidden and default off on Purchase Invoice. Invoice ACC-PINV-2026-00006 (from receipt MAT-PRE-2026-00009, bill TEST-INV-8841, net 700, VAT 91, grand 791) approved by test-accounts; 0 stock entries from the invoice, +110 from the receipt.
  Fix to older tests: stock check looks at the receipt's own stock entry; discount-copy test now reads the existing invoice (receipt is fully billed so cannot be mapped again).
Task 7: complete, python3 -I scripts/verify_purchasing.py -> 35/35 passed
  Notification "TEST-Goods received, bill pending": on receipt submit -> bell notification for role Accounts Approver (system notification only; email not tested, no outgoing mail set up).
  Report "TEST-Expiry Return Due" (query report): lines with Expiry return = Yes, stock left, today >= expiry minus the line's months, not yet expired. Uses each line's own months.
  Notification "TEST-Expiry return due (90 days)": daily, 90 days before batch expiry, to role Purchase Approver, only while stock is left. The daily timing could not be tested (runs at night); only its settings are checked. The two work side by side: the alert uses a fixed 90 days, the report uses each line's months.
  Test data added: receipts MAT-PRE-2026-00010 (TEST-reminder) and the TEST-expiry-return receipt (item A/B batches ER-SOON, ER-FAR, ER-NO).
Task 8: complete, python3 -I scripts/verify_purchasing.py -> 40/40 passed
  Modes: Cash -> Cash - TP (existing); Cheque, Bank Transfer, Mobile Banking -> TEST-Bank - TP; E-wallet -> new account TEST-Wallet - TP. Bank Draft, Credit Card, Wire Transfer (ERPNext defaults) left alone, unused.
  Needed from the owner: real bank accounts and which e-wallets (eSewa, Khalti, Fonepay...), and whether cheque/mobile banking use the same bank account.
Task 9: automated part complete, python3 -I scripts/verify_purchasing.py -> 50/50 passed
  Full chain on PUR-ORD-2026-00002 (100 x Rs5 + VAT 13%): receipts MAT-PRE-2026-00012 (60 paid + 6 bonus, net 300, VAT 39) and MAT-PRE-2026-00013 (40 + 4, net 200, VAT 26), invoices ACC-PINV-2026-00007 (339, PAID by Bank Transfer, payment ACC-PAY-2026-00008) and ACC-PINV-2026-00008 (226, unpaid), both approved by test-accounts; PO status Completed; stock +110; ledger balances; mismatch report empty; submitted receipt/invoice cannot be deleted; supplier DDA fills in by itself.
  Goals/anti-goals read-through: stock up once (PASS), no retyping of supplier details (PASS: DDA, PAN, phone come from the supplier), documents traceable and undeletable (PASS), two approvals enforced by permission not just by buttons (PASS), bonus cost spread (PASS: 100 paid + 10 free at Rs8 = 7.2727 each).
  NOT PROVEN (needs a human in a browser): Task 3 client script (bonus calc, batch auto-create, MRP per piece), the 7-column receipt table look, the row pop-up layout, the generic-name picker, invoice table, the two reports' look, bell notification look.
  Left for the user to decide (deletion/irreversible, asked not done): scratch submitted POs PUR-ORD-2026-00005, -00006, -00008, -00009 (my test mistakes; only cancel is possible); receipt MAT-PRE-2026-00006 and journal ACC-JV-2026-00002 (older leftovers); cancelled receipt MAT-PRE-2026-00008 (mine, already cancelled).
  Still open from before: Shop Admin can give System Manager; POS check and VAT sale; VAT Input/Output split; accountant questions; self-approval ON for tests (must be OFF for real use); real bank accounts and e-wallets.
Final review: self-review (no subagent: project rule). Weak spots found: (1) undo_purchasing.py is only tested on one throw-away field, not on the full set (workflows/permissions/settings); if it is ever needed, the database backup is the real safety net. (2) Paid units above the order (up to 25%) are not flagged by the mismatch report. (3) All browser-only behaviour is unproven (see Task 9).

## After the user's OK (browser check and clean-up), still 2026-12-02
- Clean-up: scratch POs PUR-ORD-2026-00005, -00006, -00008, -00009 CANCELLED; draft journal ACC-JV-2026-00002 DELETED. Receipt MAT-PRE-2026-00006 NOT touched: it is submitted and fully billed (invoice ACC-PINV-2026-00005), a finished test chain, not a draft; cancelling it means cancelling the invoice too. Left for the user.
- Browser check (agent-browser, logged in as test-shopadmin, closed afterwards; nothing saved). PASS: typing paid 100, bonus 10, rate 8 gave qty 110, rate 7.2727, amount 800, total with VAT 904; typing batch code + expiry created batch TEST-ITEM-A-UI-1 with expiry 2027-08-31 and filled batch_no; receipt table shows batch, expiry, purchase qty, rate, amount, warehouse. Test batch TEST-ITEM-A-UI-1 left behind (test data).
- Finding: the item picker column shows the BRAND name ("Medomol 500"), not the generic name. ERPNext's own item search decides that and the Item "title field" setting does not change it. The dropdown lists the generic name under the brand and typing the generic name finds the medicine. Ruling: removed the title-field setters (back to standard); column relabelled "Medicine"; generic name shows in the pop-up and the invoice. Cost if wrong: the user wanted generic name in the first column; the only way is to swap names on Item (brand into a custom field), which also changes bills. ASK THE USER.
- Finding: picking a medicine sets qty 1 by default, so a forgotten Purchase qty would save 1 unit. Ruling: browser check on Purchase Receipt save, "Row N: enter the Purchase qty". Tested in the browser (save blocked). Invoices are not blocked (expenses/services have no paid qty).
- Fixed my own bug: setup made duplicate-name checks for doctype-level Property Setters wrongly (Frappe names them "<doctype>-main-<property>"); corrected, manifest cleaned.
- Tests now 51/51.

## Names on the receipt (user's decision, 2026-12-02)
- Table now has 8 columns: Medicine (= Item Name, brand), Generic name (with strength), batch, expiry, purchase qty, rate, amount, warehouse. Owner will type the manufacturer's name inside the Item Name (so duplicate-brand risk is handled by naming, not by a rule).
- Item Code is now automatic: Stock Settings "Item Naming By" = Naming Series (undo restores "Item Code"). New medicines get STO-ITEM-2026-00001 etc. without typing. Existing TEST- items keep their codes. Test medicine TEST-auto-code-medicine (code STO-ITEM-2026-00001) left behind.
- NOT yet looked at in a browser: whether the table's first cell shows the brand name (as before) and not the STO-ITEM code. Tests 53/53.
- Browser check of the names (agent-browser, test-shopadmin, nothing saved, closed): with automatic codes the Medicine cell first showed the CODE (STO-ITEM-...). Fix: Item title field = item_name with "show title in link" on (Property Setters on Item), cache cleared. Re-checked by picking from the dropdown: cell shows the brand name, Generic name column fills by itself. Tests 54/54.
- Test medicine STO-ITEM-2026-00001 renamed to brand "TEST-Brand X 100", generic "Tab Testgeneric 100 mg" for this check.
- Limit: long brand names are cut off in the narrow cell (full name shows on hover / in the pop-up).

## Item groups and the generic-name rule (user's decision, 2026-12-02)
- Item Groups created: "Medicine" and "Other (non-medicine)" (soap, bandage, etc.). Older sample groups (Products, Pain Killer...) untouched.
- Generic name is required only when Item Group = Medicine (field rule mandatory_depends_on). Browser-checked: Medicine without generic name cannot be saved ("Generic name ... is required"); Other group does not require it. Limit: ERPNext enforces this rule only in the form, not for API or imports (an import could create a medicine with a blank generic name). Cost if wrong: blank generic cell; a report of medicines with no generic name would catch it (not built).
- Non-batch product test: TEST-Bandage 5cm (group Other, no batch, no generic name) received 20 x Rs10 on a receipt (remarks TEST-bandage) with no batch, expiry or generic name; submitted; not flagged by the mismatch report. Test records left behind: item TEST-Bandage 5cm, that receipt.
- Not yet done: manufacturer dropdown on the medicine record (I proposed it; user has not said yes). Existing items without a generic name (TEST-PARA-500, sample items) are unchanged.

## Manufacturer dropdown on PO, receipt and invoice (user's request, 2026-12-02)
- ERPNext already has a Manufacturer link on the line of all three documents, and it copies PO -> receipt -> invoice by itself (tested). Its dropdown, however, only lists makers already linked to that medicine on the Item (empty here), so it showed nothing.
- Built: Client Scripts "TEST-Purchase Order manufacturer", "TEST-Purchase Receipt manufacturer", "TEST-Purchase Invoice manufacturer" that make the dropdown list ALL manufacturers. First attempt ran too early (ERPNext re-sets its own list later on first load); the script now re-applies at later steps (form render, row add, item pick).
- Browser-checked on all three new forms (Administrator, nothing saved, closed): dropdown lists TEST-Maker A and TEST-Maker B. Not tried: clicking the dropdown by hand in the row pop-up (checked through the form's own query).
- Manufacturers are added on their own page (Manufacturer list). Test makers left: TEST-Maker A, TEST-Maker B. Test PO (title TEST-mfr) and its receipt (remarks TEST-mfr) left behind, receipt not invoiced.
- Tests now 67/67.

## Manufacturer set once on the medicine, filled on every line (user's yes, 2026-12-02)
- Check result: ERPNext already fills a line's manufacturer from the Item's standard field "Default Item Manufacturer" (stock/get_item_details.py). But that field was read-only and hidden on the Manufacturing tab, so the owner could not set it.
- Built (Property Setters on Item, setup_item_manufacturer): label changed to "Manufacturer", made editable, moved up next to the names (field_order setter). Undo removes the setters and restores the old order.
- Tested: get_item_details for PO, receipt and invoice returns the maker for TEST-ITEM-B (maker set to TEST-Maker B); browser (Administrator, nothing saved, closed): medicine form shows Manufacturer under Generic name; receipt line for TEST-ITEM-B got manufacturer TEST-Maker B with nothing typed. Tests 72/72.
- Not required: the field is optional on the medicine. Existing medicines have no maker, so their lines stay blank (staff can still pick from the all-makers dropdown). Item Name still carries the maker text as the owner wants.
- The medicine form now shows a "Series" box (STO-ITEM-.YYYY.-) because codes are automatic; staff leave it alone.
- Quirk seen in the browser: setting the item by script left Generic name blank on the line, while a real dropdown pick filled it (checked earlier). Not retested by hand this time.

## Order table matched to the receipt (user's yes, 2026-12-02)
- Purchase Order table: Medicine (renamed from Item Code), Generic name, Manufacturer, Required By, Qty, Rate, Amount. UOM and warehouse moved to the row pop-up. Tests 74/74.
- Browser (test-shopadmin, nothing saved, closed): table shows those columns; a real dropdown pick filled brand, generic name and manufacturer by itself. Manufacturer appears as the LAST column (column order follows the field order of ERPNext's own form; not moved).
- Finding: the Administrator login still shows the old columns because ERPNext saved Administrator's own column layout from earlier use (a personal setting that overrides ours). Shop users and new users get the new layout. To clear it for a login: Customize/gear icon on the table -> reset columns, or delete that user's saved layout (not done, not asked).
- Setting-by-script (my test method) leaves Generic name blank on a line, a real dropdown pick fills it. Confirmed twice now: it is my test method, not the system.

## Setup D: Item Code = brand + maker, typed (user's yes, 2026-12-02). REPLACES the "automatic Item Code" section above.
- Staff type the Item Code as brand + maker, e.g. "Crocin Advance 500 - GSK" (unique: ERPNext refuses a second one, tested). They leave Item Name empty and ERPNext copies the code into it (tested). Generic name stays our custom field. POS screen and POS receipts print the Item Name (checked in ERPNext's code), so customers see the brand + maker.
- Stock Settings "Item Naming By" is back to "Item Code" (undo restores the original). The Series box is gone from the medicine form.
- First column on PO, receipt and invoice tables is labelled "Item Name" (user's wording); the separate read-only Item Name field is hidden in the rows so the label is not shown twice. Item links display the Item Name (title field setting kept).
- Tests now 80/80. Browser (test-shopadmin, nothing saved, closed): medicine form shows Item Code (required), Item Name (empty, optional), Generic name, Manufacturer; PO line picked from the dropdown shows Item Name once, Generic name filled, columns as agreed.
- Not checked: full-page Sales Invoice / Detailed Tax Invoice print (which name they show). Maker prints on bills after the dash; owner may prefer brand only (decision for the owner).
- Test data: TEST-Crocin Advance 500 - GSK and TEST-Dolo 500 - Micro (medicines, no stock). Removed my own stray items STO-ITEM-2026-00005/6/7 (no transactions). STO-ITEM-2026-00001, -00002, -00004 remain (test items).
- Old test medicines (TEST-ITEM-A etc.) keep their old codes and brand names; unchanged.

## Names changed again (user's decision, 2026-12-02, late). REPLACES "Setup D" naming.
- Item Code = brand + maker (typed, unique). Item Name = GENERIC NAME with strength (typed by staff, required for group Medicine; form rule only, not API/import). POS and customer bills print Item Name, so they now show the generic name (user accepted; brand on bills would need a print change later).
- Tables on PO, receipt, invoice: first column "Item Code", second "Item Name" (generic). The old "Generic name" custom field (Item and rows) is kept but hidden and unused. Item links show the Item Code (title-in-link off).
- Setup copied the old generic name into Item Name for existing test medicines (TEST-ITEM-A, TEST-ITEM-B, STO-ITEM-2026-00001, the two Crocin/Dolo test items). Expiry Return Due report's "Generic name" column now reads Item Name.
- Tests 79/79. NOT checked in a browser yet: new columns, Item form, item picker look.
- Invoice list now shows Paid/Unpaid/Overdue once approved (Workflow state Approved: 'avoid_status_override'=1; set by setup). Tests 80/80. Not browser-checked. PO list still shows workflow state.

## Return goods to supplier, tested by API (user asked, 2026-12-03). Not built as a new feature: ERPNext's own return works with our setup.
- Step 1 (stock): Purchase Receipt MAT-PRE-2026-00013 -> "Return" -> receipt MAT-PRE-2026-00016 (remarks TEST-return to supplier): 10 of batch TEST-PARA-500-P2. Batch 44 -> 34, item stock 186 -> 176. Value -45.46, VAT -5.91.
- Step 2 (money): Debit Note ACC-PINV-2026-00009 made from invoice ACC-PINV-2026-00008 (-10 units, Update Stock off): total -51 (rounded; Round Off 0.37), ledger: Creditors debit 51, VAT credit 5.91, Stock Received But Not Billed credit 45.46. Stock did not move twice (176 before and after). Original invoice status became "Debit Note Issued".
- The supplier now owes the shop Rs51 (invoice was already paid): the refund or credit against the next bill is a Payment Entry (receive) or reduces the next bill. Not tested.
- Debit note was submitted by Administrator (bypasses our approval). Whether a debit note needs the Accounts Approver, and a clear "return" step for staff, is undecided. Not browser-checked.

## Selling/POS start (2026-12-03). Design NOT written yet (brainstorming in progress).
- User sent a sample bill (the shop's own details; stored as SHOP_* in .env): shop name/address/DDA/PAN/phone, invoice no, customer name/address/contact, "Prescribed by" (drop-down or blank), dates B.S. and A.D., time, branch, payment mode, table Sn/Particular/Batch/Expiry/Qty/Rate/Amount, Total/Discount/Rounding/Net, amount in words, return policy, E.&O.E., Dispensed By, Printed time, Received By. No VAT line on it. User wants editable Remarks at the counter (option 1: counter note).
- POS screen (/desk/point-of-sale) works as Administrator. Checkout was BLOCKED by "Outdated POS Opening Entry" (session from 1 Dec). Closed it with POS-CLO-2026-00001 and opened a new session (opening entry for TEST-Counter-1, Cash 0). Daily close/open needed in real use.
- POS screen has a "+ Add Remark" box but ERPNext's code never saves it to the invoice (read from code; NOT tested). Options given: A patch POS code, B use normal Sales Invoice form (is_pos), C add note after sale. User said "first use the POS screen"; not decided.
- VAT in POS: 3 x Rs3 = 9.00 + 13% 1.17 = 10.17, shown as Grand Total Rs10.00 (rounded to whole rupee). Test sale not completed yet.
- Only TEST Paracetamol 500mg has a selling price (Rs3); other items show Rs0.
- No menu link to the POS screen: reach it via search bar "Open Point Of Sale" or /desk/point-of-sale.
- Address BG Mall-Billing linked to Company Test Pharmacy (I added the link); BG Mall-Billing-1/-2 are unlinked duplicates. POS Profile TEST-Counter-1 Company Address = BG Mall-Billing (set by the user).
- Invoice list shows Paid/Unpaid after approval (workflow setting). Returns to supplier tested (MAT-PRE-2026-00016, debit note ACC-PINV-2026-00009).
