# Test 3: buying, approval, POS, hiding a screen (2026-12-02)

| Check | Result |
|---|---|
| Purchase Order (API + browser) | PASS, 100 x Rs5 + 13% VAT = 565 |
| Receipt approval workflow | PASS, stock only enters after Approve |
| Receipt -> Invoice link | PASS, receipt 100% billed |
| VAT on that Purchase Invoice | FAIL (no tax row; needs a default tax template) |
| POS sale | PASS for stock/cash (80 -> 75); no VAT at the time. Profile fixed, re-test pending |
| Hide Material Request | PASS, via Custom Sidebar + permissions |

Open: POS screen check as admin@gmail.com; redo POS sale with VAT; default purchase tax; Reports "Received Items To Be Billed".
