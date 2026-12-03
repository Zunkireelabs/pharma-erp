# Test 6: Accounting (2026-12-01, via API)

| Check | Result | Detail |
|---|---|---|
| Chart of accounts | PASS | 95 accounts created by wizard (assets, liabilities, income, expenses, VAT). Added `TEST-Bank - TP` under Bank Accounts. |
| Journal entry | PASS | ACC-JV-2026-00001: Rent 5,000 debit / Cash 5,000 credit, submitted. |
| Payment entry vs invoice | PASS | ACC-PAY-2026-00001 paid 1,000 of ACC-SINV-2026-00003 (1,130) into TEST-Bank. Invoice became "Partly Paid", 130 outstanding. |
| Purchase invoice + VAT | PASS | ACC-PINV-2026-00001: 500 + 65 VAT = 565, VAT booked to `VAT - TP`, Creditors 565. |
| Budget | PASS | BUDGET-00000001: Utility Expenses 3,000 (Stop). A 4,000 journal was blocked ("will be exceeded by 1,000"). |
| Reports | PASS | Trial Balance debit = credit = 8,175. Balance Sheet balances (assets -3,590 = liabilities 390 + loss -3,980). P&L runs. |
| Bank reconciliation | NOT TESTED | needs a bank statement import. |
| Approval workflow | NOT TESTED | none configured yet. |

Notes
- Budget in v16 is one account per budget (older versions allowed a table of accounts).
- Stock Received But Not Billed shows -240: test receipts and the purchase invoice were not linked. Test noise, not a bug.
- Cash shows -5,000 because no opening cash was entered. Normal for a test.
- Leftover draft: ACC-JV-2026-00002 (the blocked 4,000 journal). Not submitted, no effect on books.
