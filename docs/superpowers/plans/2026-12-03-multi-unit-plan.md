# Task 18: several units per medicine (Pcs, Strip, Box and more) - investigation and PLAN (nothing applied)

Status: read-only investigation done 2026-12-03 (API reads, read-only SQL, ERPNext source in the container, the POS bundle). No data, no stack, no TEST record was changed. Waiting for the lead's approval.
User decision: use ERPNext's own UOM conversion table on the Item (UOMs tab), not `custom_pieces_per_strip`. The unit list must not be hard-coded to three units.

## 1. Stock unit
- Facts: every stock ledger line (49 rows, 11 items) is in `Nos`. 16 of 18 items have stock unit `Nos`; `1234` (Nico Paracetamol, the user's own test item) has `Strip` and no stock; `34253` (user's) holds 120 `Nos`. Units that exist: Nos, Strip (not "whole number"), Box, Unit. There is NO `Pcs` or `Tablet` unit.
- ERPNext refuses to change an item's stock unit once it has a stock ledger line or open orders (`check_stock_uom_with_bin`: "cannot be changed directly because you have already made some transaction(s) with another UOM"). So existing items with stock stay as they are.
- Proposal: add UOM `Pcs` (whole numbers only); set Stock Settings default unit to `Pcs` so every NEW medicine starts with Pcs as the base unit and the UOM table gets rows Strip (x pieces) and Box (x pieces). Existing TEST items (stock in Nos) stay on `Nos`: for them Nos plays the piece role. Nobody has entered real medicines yet, so no real data needs converting.
- Alternative (needs the lead's call): rename UOM `Nos` to `Pcs` (ERPNext allows renaming a UOM and rewrites every link, including submitted documents). One step, but it rewrites history rows and is not tested here; I do not recommend it.
- Open question for the user: should Strip, Box and Pcs all be whole numbers only? Today Strip allows decimals (somebody set that). Half a tablet would need a decimal Pcs.

## 2. Purchase side (PO, Receipt, Invoice rows)
- Each row already has `uom` and `conversion_factor`; ERPNext fills the factor from the item's UOM table, and stock quantity = qty x factor, stock rate = rate / factor. Our BONUS_JS sets qty = Purchase qty + Bonus qty and the spread rate in the row's own unit, so it stays correct for Box or Strip lines with no change (rate per Box, bonus in Boxes). Bonus-mismatch report compares qty with paid + bonus in the same unit: fine.
- FOUND RISK 1: a unit that is not in the item's table converts at 1 SILENTLY (checked: Box and Strip give factor 1 on TEST-ITEM-B). Today's data has 4 such rows (1 PO, 1 receipt, 1 invoice with Box, 2 receipt rows with Strip; all TEST, submitted, stay as they are, listed in the ledger). Fix: turn ON Stock Settings "allow UOM with conversion rate defined in item" (also needed for POS, section 4) and add a Client Script check on PO/Receipt/Invoice that refuses a row whose unit is not in the item's table. (Server Scripts stay off.)
- FOUND RISK 2: the PO table hides the unit column (moved to the pop-up); the receipt/invoice table has no unit column. Add the unit and factor to the visible columns of all three so the clerk sees what they chose.
- Batch: the batch quantity is kept in pieces (stock unit): 3 Boxes of 10 strips of 10 pieces become 300 pieces. Fine, one batch per row as today.

## 3. MRP with three units
- Today: `custom_mrp_piece = custom_mrp_strip / item.custom_pieces_per_strip`.
- New: the clerk types the MRP of the unit bought (label becomes "MRP per unit bought"; the field name `custom_mrp_strip` stays so reports, the price rule and the manifest do not break). `custom_mrp_piece = entered MRP / row conversion factor`. Recalculated when MRP, unit, item or factor changes.
- The selling-price rule (newest receipt MRP, Client Script), the catch-up, the three TEST- price reports and the MRP drift report all use `custom_mrp_piece` only: unchanged. Item Price is stored per stock unit (piece), as today.
- Rounding: a strip price is piece price x factor, rounded to 2 decimals; MRP 100 over 7 pieces gives 14.2857 per piece and 100.00 per strip again (test).

## 4. Selling side (POS)
- The POS item card already has a UOM field, a conversion factor and a rate; changing the unit re-asks the server for the price. With Price List "price not UOM dependent" = off (it is), strip price = piece price x factor automatically, unless a unit-specific Item Price exists. VAT-inside is per row amount, so it stays right (to be tested for a strip and a box).
- Stock check for the line uses qty x factor (seen in the bundle). The grid and card show stock as whole units (stock // factor), so 25 pieces show as 2 Strips of 10: acceptable, to be mentioned to the user.
- FOUND RISK 3: with the Stock Settings flag off, the POS unit dropdown lists ALL ~200 units. Turn it on (same switch as section 2): the dropdown then lists only the item's own units.
- Default unit on the counter: ERPNext uses the stock unit (Pcs) unless the item has "Default Sales Unit" set; the cashier changes the unit in the item card (one extra click per strip line). Question for the lead/user: default sale unit per medicine = Strip or Pcs?
- UNVERIFIED until built and browser-tested: earliest-expiry-first when one Strip spans two batches; the batch quantity check across units; the line saving in the POS patched screen.
- POS patch ZUNKIREE-POS-PATCH v2 and the image: expected NO change (the unit field is ERPNext's own). If the browser test shows otherwise I will say so before touching anything; any image rebuild/recreate is the user's terminal.

## 5. Bill
- FOUND DEFECT in the print format: for a row the bill takes batch quantities from the Serial and Batch Entry (in PIECES) but the rate from the row (per row unit). A Strip line would print "10" pieces next to a per-strip rate, and a multi-batch split would compute quantity x rate wrongly. Fix: show quantity = batch pieces / row factor, and print the unit after the quantity only when the row unit is not the stock unit ("2 Strip"); piece-only bills stay identical to docs/bill-reference-inventree.txt. Rate = per row unit. Tests for a Strip line, a Box line, a mixed bill and a two-batch strip.

## 6. `custom_pieces_per_strip`
- Value is 1.0 on all 18 items and no document depends on it, so nothing needs migrating. Keep the field but hide it and mark it legacy ("not used"); stop using it in the MRP script. Undo: unhide (manifest, Property Setter). Removal later is a separate decision.

## 7. Effort, risks, tests
- Effort: about one working session of build plus a browser test pass. Steps: (A) UOM Pcs, Stock Settings (two settings, old values in the manifest), item UOM rows for the TEST medicines used by tests; (B) purchase scripts and visible columns; (C) MRP script and label; (D) bill template; (E) POS browser verification; (F) HANDOFF and ledger.
- Risks: each real medicine needs its Strip/Box factors typed once (data work for the shop); mixed Nos/Pcs naming on old test items; ERPNext's rounding on strip prices; floored stock display; submitted TEST rows with factor 1 stay wrong; an ERPNext migrate could reset the two settings (re-run setup).
- Tests (written first, watch RED): 1 Pcs unit exists and is whole-number; 2 Stock Settings flag on and default unit Pcs, old values in manifest; 3 a Box-unit PO line converts qty and rate (10 pieces/strip, 10 strips/box: 1 Box = 100 pieces; rate per piece = rate/100); 4 a unit not in the item table is refused on PO/Receipt/Invoice; 5 BONUS: 2 Box + 1 bonus Box at bill rate gives qty 3 Box, spread rate, stock 300 pieces; 6 MRP: MRP per Box 1000 -> piece 10, per Strip 100 -> piece 10, a 7-piece case; 7 price rule gives the same Item Price from a Box receipt and a Strip receipt; 8 the three price reports still list the same rows; 9 POS line in Strip: price = piece x factor, VAT-inside exact, stock lowered by factor x qty; 10 earliest-expiry-first across two batches for a Strip sale; 11 stock-per-batch check refuses more than the batch holds in any unit; 12 bill: Strip line, Box line, mixed, two-batch (quantity, unit text, rate, amount, reference layout); 13 legacy field hidden; 14 undo restores settings, UOM table rows and legacy field; setup idempotent; 15 browser: unit dropdown lists only the item's units; cashier sells a loose piece and a strip on one bill.
- Needs the user (through the lead) before the build: Pcs vs renaming Nos; whole numbers for all units; default sale unit; whether other products (non-medicines) get the same Strip/Box habit.
