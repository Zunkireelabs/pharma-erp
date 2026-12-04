# pharma-erp

Evaluation of ERPNext as a replacement for the pharmacy system in `../pharmacy-inventory` (InvenTree + Nexa, live in production).
Owner needs full accounting in the system, so we are testing whether ERPNext fits a Nepal pharmacy.

**Read `HANDOFF.md` first** (state, how to run, results, open work). Test results are in `notes/`; the checklist is in `README.md`.

## Rules
- Never touch `../pharmacy-inventory` from here. Read-only look at it is fine.
- Git repo: github.com/Zunkireelabs/pharma-erp. Deploys go ONLY through GitHub Actions (CI/CD master guide): push to `main` deploys
  production (`pharma-inventory.zunkireelabs.com`); staging is not set up yet. Never edit files on the VPS by hand.
  Ask before any commit, push or merge.
- Ask before anything destructive or that cannot be undone (deleting volumes, `colima delete`, `docker system prune -a`, deleting data).
- All test records are prefixed `TEST-`. Keep it that way.
- Explain in simple words; the user is not a developer-level reader of Docker or ERP internals. Keep answers short, tables are welcome.
- Do not use subagents or background agents; work natively.
- Browser: the user prefers to view pages themselves (VS Code Simple Browser or their own browser). Drive a browser with `agent-browser` only when asked, and close it afterwards.
- Never use the user's real email or personal details in ERPNext or any outside service.
