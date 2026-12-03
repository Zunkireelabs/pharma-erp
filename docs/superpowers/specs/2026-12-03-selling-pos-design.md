# Selling / POS design (2026-12-03)

Status: DRAFT, waiting for the user's approval. Nothing in this design is built yet.
Scope: ERPNext v16.61.0, local test only (http://127.0.0.1:8080). Company Test Pharmacy, NPR. Test records start with `TEST-`.

## 1. Why
The pharmacy system (`../pharmacy-inventory`, InvenTree + Nexa) has no accounting. The owner wants one standalone retail pharmacy system: buying, stock, selling, accounts. Purchasing is built (80/80 checks). This design covers **selling at the counter**.
Success: counter staff sell medicines in a few clicks; stock drops by batch, earliest expiry first; VAT is right; the printed bill looks like the user's current InvenTree bill; credit customers are tracked.

## 2. Goals
- Cash sale on the ERPNext POS screen (`/desk/point-of-sale`), batch picked earliest-expiry first.
- Selling price = MRP, **VAT 13% inside the price** (customer pays exactly the MRP). A VAT line shows on the bill.
- Staff-editable **Remark** at the counter, printed on the bill.
- **Prescribed by**: doctor dropdown (optional), staff can add a new doctor on the spot; NMC number optional and printed only when saved.
- **Credit sales** with full customer details, a credit limit and a credit period.
- Our own bill print matching the user's InvenTree bill (see section 6).
- Daily POS close and open routine with a clear message when a session is old.
- Selling price on every medicine.
- Branding: app name **Zunkiree Pharma**, logo a simple "+" sign (placeholders; one place to change later).

## 3. Non-goals (later, separate steps)
Customer returns and credit notes; expiry write-off; CBMS/IRD reporting; real bank accounts and e-wallets as payment modes; per-branch stock; the VAT Input/Output account split.

## 4. Anti-goals (a failure even if it technically works)
- A sale that lowers stock twice or from the wrong batch.
- A bill whose VAT or total differs from what the customer paid without the Rounding line explaining it.
- A patch to ERPNext's POS that silently disappears after an update.
- Customers seeing the ERPNext/Frappe name (branding step).
- Counter staff needing more than a few clicks or typing a price.

## 5. Decisions made by the user (2026-12-03)
| Topic | Decision |
|---|---|
| Names on the bill | Bill prints Item Name only. Medicine: Item Name = generic name with strength. Non-medicine: Item Name empty, ERPNext copies the Item Code (brand + maker). Item Code never prints. |
| Same generic, two brands | Prints the same on the bill (accepted); batch column tells them apart. |
| Remark | Fix the POS screen (option A) so the typed remark is saved. Remark prints on the bill. |
| Return policy | A standard text, edited in one place, printed on every bill. Starts as the user's sample wording (15 days, original bill, cold-chain not returnable). |
| VAT on the bill | Show a "VAT 13%" row (option B). |
| Prices | MRP includes VAT. |
| Prescribed by | Staff pick the doctor and add new doctors. NMC number if necessary. |
| Credit | Staff choose the payment; if anything is due they must pick or create a customer with full details. Admin or permitted staff set the default credit limit and credit period. |
| Customer kinds | Person: name, phone, address. Company: company name, contact person, phone, address, PAN/VAT. Walk-in cash sales use one default customer "Walk-in". |
| Branding | Name Zunkiree Pharma, logo "+" for now. |
| Bill reference | The InvenTree bill in `temp-ss/Screenshot 2026-12-03 at 07.35.03.png`. |

## 6. The bill (print format)
Monospaced, one column, dashed lines, as the InvenTree bill:
- Header: shop name, address, DDA No, PAN, phone (from the Company record), "INVOICE".
- Left: Invoice No. Right: Date (B.S.), Date (A.D.), Time, Branch, Payment Mode.
- Customer lines (Name, Add, Contact) only if a customer other than Walk-in is picked. "Prescribed by: Dr X (NMC n)" only if a doctor is picked.
- Table: Sn, Particular (Item Name), Batch, Expiry (MM/YYYY), Qty, Rate, Amount.
- TOTAL, DISCOUNT, **VAT 13%** (extra row; amount inside the price), ROUNDING, NET AMOUNT. Paid and Balance rows only on credit or part-paid bills.
- "CUSTOMER COPY", amount in words (RUPEES ... ONLY.), Remark (if typed), Return & Refund Policy, E. & O. E., Dispensed By (user), Printed (time), Received By.
- B.S. date (user: required): ERPNext has no Nepali calendar. The B.S. calendar is not a formula (month lengths differ year by year), so the converter uses a **data table of B.S. month lengths per year** with a known anchor date (1 Baisakh 2000 B.S. = 13 Apr 1943 A.D.). The table must cover every year the shop will bill (at least 2080-2095 B.S.); the converter refuses (prints a blank, and a test fails) for a date outside the table, never a wrong date. The table's source is to be checked against two independent sources. Test points from the user's bills: 02-11-2026 = 2083/07/16; 03-12-2026 = 2083/08/17.
- Amount in words (user: required): "RUPEES ... ONLY." with paise as "AND n PAISA" when the net has paise. Uses Nepali grouping (thousand, lakh, crore), not millions: Rs 192.00 = "ONE HUNDRED NINETY TWO"; Rs 1,25,000 = "ONE LAKH TWENTY FIVE THOUSAND". Tested on 0, 1, 99, 100, 1,000, 99,999, 1,00,000, 1,25,000, 1,00,00,000 and amounts with paise.
- Print is built as a custom Print Format (ERPNext's standard bill shows code and name and several duplicate total lines).

## 7. Credit
- Customer record carries the details above. Credit sale needs a customer with those details (not Walk-in).
- Default credit limit and credit period: set once (Company "Default Credit Limit" and default payment terms); each customer can override. User's decision: for now **only the Admin** can set the default credit limit and period, edit a customer's own limit or period, and override a block. The admin decides later whom to give this to: a role named **"Credit Manager"** is created with these permissions and nobody holds it at the start; the admin gives it to a person by adding the role on that user. (Role name is my call.)
- A credit sale over the limit is blocked (ERPNext credit-limit check); a role that may bypass is set by the admin.
- POS partial payment is allowed only so a sale can be part-paid or unpaid; the unpaid amount becomes money owed. Later payment is a Payment Entry against the bill.

## 8. Approaches considered
| Approach | Trade-off | Verdict |
|---|---|---|
| ERPNext POS + small patch + custom print format + settings/custom fields | Fast counter; patch can be lost on image update | **Chosen** (user picked "A", the POS fix) |
| Normal Sales Invoice form with POS mode | Remark works out of the box; slower at the counter | Rejected (user wants the POS screen) |
| Build our own POS screen | Weeks of work, duplicates batch and stock logic | Rejected |

## 9. Constraints and risks
- The POS screen is a pre-built file in the Docker image. The patch (Remark saved to the invoice, Prescribed by dropdown, customer details) is lost when ERPNext is updated or the container is recreated. Mitigation: one script re-applies it; a test fails when it is missing; the assets must be rebuilt after patching (mechanism to be proven first, step 1 of the plan).
- A Shop Admin can give itself System Manager; self-approval is on for tests. Both must be fixed before real use (not part of this build).
- Whether medicines are VAT-exempt is unconfirmed (accountant). Mitigation: VAT is a default per item, so the answer changes one setting.
- Rounding to a whole rupee: a Rs3.39 sale becomes Rs3.00; the Rounding line shows it.

## 10. Calls I made (the user has not confirmed these)
- Selling price (MRP) follows the MRP typed on the purchase receipt AUTOMATICALLY (user's decision, 2026-12-03, replacing my earlier "never overwrite" rule): the newest receipt's MRP replaces the medicine's price, even a hand-set one. Mechanism: a Client Script on Purchase Receipt submit (Server Scripts stay off) plus a catch-up script and the MRP drift report as a safety net. A manager can still change a price by hand until the next receipt. Items with no receipt MRP get Rs0 and a report lists them. When batches of one medicine carry different MRPs, the price is the MRP of the **most recently received batch** (my rule; the plan must also show a warning when an older batch with a higher MRP is still in stock). The plan must check where the receipt stores MRP before relying on this.
- VAT inside the price: the sales tax row is set to "Included in Print Rate" so net = price / 1.13 and VAT = price - net. The plan must prove it with a test sale (MRP 100 gives VAT 11.50) before anything else depends on it.
- Step 1 of the plan is a **spike**: prove the POS patch can be applied, rebuilt, survive a container restart, and be detected when missing. If it cannot, stop and bring the options back to the user before building the rest. Also test early that POS partial/unpaid sale and the credit-limit check work on the POS screen.
- Daily close and open: staff open the POS in the morning and close at night; an old open session shows a plain message, not "Outdated POS Opening Entry".
- Return policy starts at 15 days (the sample); the user said "one week" as an example, so wording is theirs to change.
- Doctor list: the Doctor record holds name and optional NMC number only.
- Test setup scripts, manifest, undo and verification follow the purchasing build pattern (`setup_selling.py`, `verify_selling.py`, `undo_selling.py`, manifest). Backup before any change.
- Customer returns are left for the next build.

## 11. Left to the builder
Exact field names, the print format's HTML, how the converter and number-to-words are written, the patch mechanism, how default credit values are stored, the test list.

## 12. Verification the plan must include
- Sale of N units across two batches takes earliest expiry first; stock ledger and batch quantities agree.
- Inside-VAT sale: MRP 100 gives VAT 11.50 and Net 100.00 (rounding shown).
- Remark and doctor saved on the invoice and printed; omitted when blank.
- B.S. converter matches both test dates plus year edges (last day of a B.S. year, 1 Baisakh), and refuses dates outside its table.
- Amount in words matches the Nepali-grouping test list in section 6.
- Only Admin can change credit limits; a user given the "Credit Manager" role can, and loses it when the role is removed.
- Credit sale: part-paid and unpaid, over-limit blocked, bypass role works, payment later marks it Paid.
- Patch present after a container restart; test fails if removed.
- Browser check by the user, one step at a time (their own browser).
