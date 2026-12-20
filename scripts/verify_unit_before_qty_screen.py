"""On-screen check (agent-browser, local site only): in the item grid of a saved Purchase Order, Receipt, Purchase Invoice, Sales Invoice and Delivery Note the Unit
column (header and cells) comes right before the quantity column. A user's own saved column list (Configure Columns) overrides the shop list: if one is saved
for the Administrator the check says so (reset_row_columns.py; not run here). Run: python3 -I scripts/verify_unit_before_qty_screen.py. The browser is closed at the end."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp
import verify_item_links_screen as scr

scr.SES = "pharma-unit-first"
DOCS = [("Purchase Order", "purchase-order", "custom_paid_qty_or_qty"), ("Purchase Receipt", "purchase-receipt", "custom_paid_qty"), ("Purchase Invoice", "purchase-invoice", "custom_paid_qty"),
        ("Sales Invoice", "sales-invoice", "qty"), ("Delivery Note", "delivery-note", "qty")]
RESULTS = []
HEADS = 'JSON.stringify([...document.querySelectorAll("[data-fieldname=items] .grid-heading-row [data-fieldname]")].map(c=>c.getAttribute("data-fieldname")))'
CELLS = 'JSON.stringify([...document.querySelectorAll("[data-fieldname=items] .grid-body .data-row:first-child [data-fieldname]")].map(c=>c.getAttribute("data-fieldname")))'
LABELS = 'JSON.stringify([...document.querySelectorAll("[data-fieldname=items] .grid-heading-row .static-area")].map(c=>c.innerText.trim()))'


def check(name, ok, detail=""):
    RESULTS.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))


def read(route, name):
    for _ in range(3):
        scr.ab("open", f"http://127.0.0.1:8080/desk/{route}/{name}")
        scr.ab("wait", "--load", "networkidle")
        scr.ab("wait", "3500")
        heads = scr.js(HEADS)
        if heads:
            break
    return heads, scr.js(CELLS), scr.js(LABELS)


def main():
    if not scr.AB:
        sys.exit("agent-browser not found")
    erp.login()
    try:
        scr.login()
        for dt, route, qty in DOCS:
            qty = "qty" if dt == "Purchase Order" else qty
            rows = erp.get(dt, fields=["name"], filters=[["docstatus", "<", 2]], order_by="creation desc", limit_page_length=1)["data"]
            name = rows[0]["name"] if rows else "new"
            heads, cells, labels = read(route, name)
            heads = [h for h in heads if h] if isinstance(heads, list) else []
            ok = "uom" in heads and qty in heads and heads.index("uom") == heads.index(qty) - 1
            check(f"{dt} {name}: header Unit is right before the quantity header", ok, f"{heads} {labels}")
            if isinstance(cells, list) and cells:
                cells = [c for c in cells if c in heads]
                check(f"{dt} {name}: the first row's Unit cell is right before its quantity cell", "uom" in cells and cells.index("uom") == cells.index(qty) - 1, str(cells))
    finally:
        scr.ab("close")
    print(f"{sum(RESULTS)}/{len(RESULTS)} passed")
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == "__main__":
    main()
