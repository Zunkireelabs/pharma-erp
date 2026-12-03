# Test 1: batch + expiry (2026-12-01) - PASS

Setup (ERPNext v16.61.0, company "Test Pharmacy", NPR, Nepal, FY 16 Jul - 15 Jul):
- Stock Settings: `enable_serial_and_batch_no_for_item` = 1 (v16 hides batches until this is on);
  `pick_serial_and_batch_based_on` = Expiry (default is FIFO, which is wrong for a pharmacy).
  `auto_create_serial_and_batch_bundle_for_outward` was already 1.
- All test records are prefixed `TEST-`: item TEST-PARA-500, supplier TEST-Supplier, customer TEST-Customer,
  batches TEST-B-LATE / TEST-B-EARLY, receipts MAT-PRE-2026-00001/2, invoice ACC-SINV-2026-00001.

Method: receive the LATE-expiry batch first (100, exp 2027-12-01), then the EARLY one (30, exp 2027-03-01),
so FIFO would pick the wrong batch. Sell 40 on a Sales Invoice with Update Stock, no batch chosen by hand.

Result:
- Auto-picked EARLY 30 + LATE 10 (earliest expiry first, spans batches). Balance after: EARLY 0, LATE 90.
- Expiry report "Batch Item Expiry Status" lists both batches with qty and days to expiry (90 / 365).

Not yet covered: VAT 13% (invoice total was 120 with no tax), POS screen, selling a batch that is already expired
(should be blocked), returns, and the Nepal-specific items in README item 4.

Cleanup before real use: delete the TEST- documents or recreate the site.
Scripts: scratchpad `erp.py` (REST helper, localhost only).

# Test 2: VAT 13% (2026-12-01) - PASS (mechanics only)

- Choosing Nepal in the wizard created a ready-made `Nepal Tax - TP` template (sales and purchase): VAT 13%, On Net Total,
  account `VAT - TP`. No manual tax setup needed. (This corrects the earlier assumption that there was no Nepal support.)
- ACC-SINV-2026-00003: 10 x 100 -> net 1000, VAT 130, total 1130. GL: Debtors Dr 1130, Sales Cr 1000, VAT Cr 130,
  plus COGS Dr 20 / Stock in Hand Cr 20 (stock valued at purchase cost 2). Batch picked: TEST-B-LATE 10 (early batch already sold out).
- API gotcha: setting `taxes_and_charges` alone does NOT fill the tax rows over the REST API (the screen does it for you).
  ACC-SINV-2026-00002 was submitted without VAT by mistake and cancelled. ERPNext keeps it as "Cancelled" and cannot delete it,
  which is the behaviour the IRD no-deleted-invoices rule needs (to be confirmed with the accountant).

Still open: whether medicines are VAT-exempt in Nepal (ask accountant; ERPNext supports exempt via item tax templates),
PAN/VAT number fields on invoices, BS dates, IRD/CBMS billing, POS screen, expired-batch blocking, accounting checks (item 6).
