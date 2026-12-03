# Pharmacy Retailer: Purchasing design (v1 draft, awaiting approval)

Date: 2026-12-02. Platform: ERPNext v16.61.0, Nepal, NPR, VAT 13%. Not a git repo.
This covers **purchasing only** (order, receipt, invoice, payment). Selling/POS, stock rules, accounts reports, branches and users are separate designs, to be done one at a time after this.

## Intent
Replace the live InvenTree/Nexa system with ERPNext for a **retail pharmacy** (buys finished medicines, sells them; no manufacturing). The owner needs full accounting. Staff enter goods from a paper supplier bill that normally arrives **with** the goods. The owner supplied a data-entry sheet (temp-ss/Screenshot 2026-12-02 at 14.21.02.png); this design follows it.

## Goals
- Stock goes up exactly once, at goods arrival, with the right batch, expiry, bonus and manufacturer.
- Every field on the owner's sheet has a home (see Field map).
- Two approvals: Purchase Order, and Purchase Invoice (accounts).
- VAT 13% filled automatically; bonus units priced correctly; expiry-return alerts.

## Non-goals (for now)
Selling/POS, returns and credit notes, branches, budgets, bank reconciliation, extra approval limits by amount, manufacturing, material requests (hidden).

## Anti-goals (would be a failure even if it works)
- Stock added twice (receipt and invoice).
- Staff retyping supplier details or the same line twice.
- A "temporary" receipt or invoice that cannot be traced or that can be deleted (issued documents are cancelled, never deleted).

## Constraints
- Staff are not developers; screens must be plain. Test records are prefixed `TEST-`.
- Server Scripts are switched off on this site. Everything below uses custom fields, workflows, notifications and standard settings only (no scripts).
- Production RAM cap about 1.8 GB is still unmeasured.

## Approaches considered
| | A. Receipt, then invoice (chosen) | B. One invoice adds stock | C. Invoice first, receipt optional |
|---|---|---|---|
| Screens | 2, back to back | 1 | 1-2 |
| Goods checked against bill | Yes | No | Partly |
| Late bill / partial delivery | Handled | Awkward | Handled |
| Double-stock risk | None (Update Stock hidden) | Higher | Higher |
The owner (via the user) chose **A**: type the goods on the receipt, then one click makes the invoice. This also matches the owner's "revalidate with invoice final".

## The flow
1. **Purchase Order** (purchaser). Supplier name, PAN, phone, DDA fill from the Supplier record. Order-by = logged-in user. Expected delivery: ASAP or a date.
2. **PO approval** (approver). Workflow Draft -> Pending Approval -> Approved / Rejected.
3. **Purchase Receipt** (store staff), made from the PO with one click. Staff enter batch, expiry, bonus, manufacturer, shelf, expiry-return. Submit = stock goes up. Receipt number is the **GRN**.
4. **Reminder** to accounts when a receipt is submitted ("goods received, bill pending"); report "Received Items To Be Billed" lists any left.
5. **Purchase Invoice** (accounts), made from the receipt with one click. They add bill number, bill date, discount, payment type, terms. Update Stock is OFF and hidden.
6. **Invoice approval** (accounts approver, a different person from step 5). Compares PO, receipt, bill; approval makes it final (books posted).
7. **Payment Entry** (accounts). Approval for payments comes later.
The old "TEST-Purchase Receipt Approval" workflow is retired. Self-approval is ON for testing and must be OFF for real use.

## Receipt screen layout (decided by the user, 2026-12-02)
- The items table shows only 7 columns: **generic name, batch no., expiry date, purchase qty, rate, amount, accepted warehouse** (no sideways scrolling). Rejected qty and item code are hidden from the grid.
- Every other field (brand name, manufacturer, shelf no., bonus qty, total received, rate with bonus, discount impact, expiry return Yes/No + months, MRP per strip/piece) sits in the row's pop-up (pencil), grouped under Product, Batch and shelf, Quantity, Rates, Expiry return, MRP.
- Bill discount is typed on the **receipt** (user's decision) and copied to the invoice, where accounts may still change it. Discount is spread over the lines by value.
- "Revalidate with invoice final": the user has no idea what the owner meant. My call: dropped as a field; invoice approval (accounts compare PO, receipt, bill) covers it. Re-add if the owner says otherwise.
- My call: staff pick the line by typing brand or generic name; the grid shows the generic name.

## Field map (owner sheet -> ERPNext)
| Sheet field | Where | How |
|---|---|---|
| Supplier name, PAN, phone | Supplier | Standard (tax id, phone) |
| Supplier DDA | Supplier | New custom field; shown read-only on PO/receipt/invoice |
| Invoice number, date | Purchase Invoice | Standard (bill no / bill date) |
| Total, discount, net total | Purchase Invoice | Standard; discount spread across lines by value |
| Credit / cash / partial, payment term | Purchase Invoice | Payment terms + paid amount |
| Lead time (days from ordering to arrival, owner's definition) | Item | Standard item field "Lead Time (days)"; PO expected delivery defaults to PO date + lead time (editable, or ASAP). Not on the invoice. |
| Payment procedure (how you pay the supplier: cash, cheque, bank transfer...) | Purchase Invoice (planned) and Payment Entry (actual) | Standard Mode of Payment dropdown; each mode needs a linked account |
| Purchase entry no | Purchase Receipt / Invoice | Sequential naming series |
| Number of products | Receipt | Count of lines (standard total) |
| Generic name (includes strength, e.g. "Tab Paracetamol 500 mg") | Item | One new custom field; shown on lines. No separate strength field (owner's decision) |
| Product (brand) name | Item | Standard item name |
| Manufacturer | PO / receipt / invoice line | Standard Manufacturer dropdown; shows **all** manufacturers; added on its own page |
| Batch, expiry | Receipt line | Standard batch fields |
| Purchase qty, rate | Lines | Standard |
| Bonus qty | Receipt line | New field; total received = paid + bonus |
| Shelf number ("self no.") | Receipt line / Item | New text field (assumed meaning) |
| Expiry return Yes/No, months before | Receipt line, kept on Batch | New fields; notification fires N days before expiry when Yes |
| Rate with / without bonus | Receipt line | Both stored; stock valued with bonus spread |
| Discount impact per line | Invoice | Standard discount distribution |
| MRP per strip / per piece | Item price list "MRP" | Price list + unit conversion (strip = N tablets) |
| Order by, expected delivery | PO | Owner = creator; expected-delivery field |
| GRN note | Receipt | Receipt number / remarks |

## Decisions made by me (for you to check)
- Bonus cost: **spread** the paid amount over paid + bonus units (100 at Rs5 + 10 free = Rs4.55 each). Alternative (bonus at Rs0) rejected: distorts profit.
- Expiry-return alert default: **90 days** before expiry, adjustable per line (months field).
- Manufacturer dropdown shows all manufacturers (user's decision).
- Default purchase tax = Nepal Tax - TP (already set). Plan: split into VAT Input / VAT Output accounts.
- Material Request stays hidden. Unused modules stay visible (hiding them moved the menu).
- Units: item stocked in the smallest sold unit (strip), purchase unit box via conversion; loose tablets to be tested separately.

## Open questions (need the owner or the accountant)
1. Are any medicines VAT-exempt? Must the bill show PAN/VAT? Is CBMS required?
2. Payment modes are settled (Cash, Cheque, Bank Transfer, Mobile Banking, E-wallet). Still open: how many real bank accounts, and which e-wallets (eSewa, Khalti, Fonepay...)? Proposal: Cash -> Cash box; Cheque, Bank Transfer, Mobile Banking -> bank account; E-wallet -> its own wallet account. Test build uses the existing TEST-Bank - TP and a TEST wallet account.
3. "self no." = shelf number? Confirm.
4. Does DDA belong to the supplier only, or also to each product (DDA registration)?
5. Shop Admin can give itself System Manager; fix needs Server Scripts enabled (security setting) or a different approach.

## Left to the builder
Exact field names and layout; workflow states and who holds each role; notification wording; naming series format; test script that runs PUR-ORD-2026-00002 through the whole chain with `TEST-` data.
