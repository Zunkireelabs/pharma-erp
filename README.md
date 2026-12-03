# pharma-erp (ERPNext evaluation)

Goal: decide whether to move the pharmacy system from InvenTree (Nexa, in `../pharmacy-inventory`) to ERPNext, because the owner needs full accounting (ledger, journals, payment entries, banking, taxes, budgets, approvals) inside the system.

Production (`../pharmacy-inventory`) keeps running unchanged during the trial. This folder is a separate test environment. Nothing here touches the production VPS.

## Checklist (time-boxed: a few days)
Pass/fail for each. Notes go in `notes/`.

1. **Batch and expiry (must-have)**: receive stock with batch + expiry; expiry report; sale picks earliest-expiry-first.
2. **Counter billing**: POS speed and usability for counter staff.
3. **Server size**: RAM needed at pharmacy usage. Current production caps total about 1.8 GB (384m + 128m + 768m + 512m).
4. **Nepal tax and invoice rules** (verify current rules with the owner's accountant; the list below is from memory, not checked):
   - NPR currency, VAT 13%, buyer/seller PAN/VAT numbers on invoices.
   - IRD-compliant billing: sequential invoice numbers, no deleting issued bills (cancel/credit note only); check whether the IRD CBMS (billing monitoring) integration is required for this business.
   - Fiscal year starts mid-July (Shrawan); Bikram Sambat (BS) dates on bills/reports.
   - Pharmacy: batch and expiry on bills; check Department of Drug Administration record-keeping needs.
   - ERPNext has no official Nepal localization that I know of; confirm what a community setup would need.
5. **Branches**: per-branch stock and per-branch permissions.
6. **Accounting**: chart of accounts, journal entry, payment entry, banking, taxes, budgets, approval workflow.

## Decision
- All pass: plan the move; migrate (only 6 parts, 6 stock items, 6 bills exist today).
- Batch/expiry or server size fails: stay on InvenTree and build only the accounting parts needed, or use ERPNext only for Accounts.

## Status
- [x] Country confirmed: Nepal
- [x] Test instance set up (not on the production VPS): ERPNext v16.61.0 via frappe_docker/pwd.yml, project name `pharma-erp`, http://localhost:8080 (Administrator, password set in .env, localhost only). Start: `docker compose --env-file .env -p pharma-erp -f frappe_docker/pwd.yml up -d`.
  - Gotcha: pull the image once first (`docker pull frappe/erpnext:v16.61.0`). Starting the stack on a cold cache pulls it ~9x in parallel and filled the disk.
  - Colima was reset on 2026-12-01 (40 GB disk cap, 6 GB RAM). Old Docker volume backups: ~/docker-volume-backups/2026-12-01/.
- [ ] Checklist items run
- [ ] Decision made
