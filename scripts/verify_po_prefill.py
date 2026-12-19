"""Receipt rows made from a Purchase Order start with Purchase qty = PO qty and Supplier bill rate = PO rate (bonus 0). Local site only, TEST- data.
Part 1: the rule as a pure function (Node). Part 2: the installed Client Script. Part 3: on screen (agent-browser, closed at the end): receipt from a PO,
edit qty/rate and save, reopen, bonus by hand, PO in Box. Part 4: a Purchase Invoice made from the saved receipt carries the numbers.
Run: python3 -I scripts/verify_po_prefill.py   (after setup_purchasing.py; not in parallel with the other suites)"""
import json, os, subprocess, sys, time, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp, runlock
import verify_item_links_screen as scr
import verify_purchasing as vp

HERE = os.path.dirname(os.path.abspath(__file__))
UNIT_JS = os.path.join(HERE, "unit_rules.js")
scr.SES = "pharma-po-prefill"
RESULTS = []
MAKER = "TEST-Maker A"  # an explicit maker: a PO line that took the item's default TEST-Maker would block the swap-undo test of verify_purchasing
MK = "erpnext.buying.doctype.purchase_order.purchase_order.make_purchase_receipt"


def check(name, ok, detail=""):
    RESULTS.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))


def test_rule_node():
    row = {"item_code": "X", "purchase_order_item": "p1", "qty": 10, "rate": 8}
    prog = open(UNIT_JS).read() + f"""
const row = {json.dumps(row)};
console.log(JSON.stringify([
  zkPoPrefill(row),
  zkPoPrefill({{...row, custom_paid_qty: 7}}),
  zkPoPrefill({{...row, custom_bill_rate: 9}}),
  zkPoPrefill({{...row, custom_paid_qty: 7, custom_bill_rate: 9}}),
  zkPoPrefill({{...row, custom_paid_qty: null, custom_bill_rate: ""}}),
  zkPoPrefill({{...row, purchase_order_item: ""}}),
  zkPoPrefill({{...row, item_code: ""}}),
  zkPoPrefill({{...row, qty: 0}}),
  zkPoPrefill(null)]));"""
    r = subprocess.run(["node", "-e", prog], capture_output=True, text=True)
    got = json.loads(r.stdout) if r.returncode == 0 else r.stderr[-200:]
    want = [{"custom_bill_rate": 8, "custom_paid_qty": 10}, {"custom_bill_rate": 8}, {"custom_paid_qty": 10}, None,
            {"custom_bill_rate": 8, "custom_paid_qty": 10}, None, None, None, None]
    check("pre-fill rule (Node): both empty -> PO qty and rate; only the empty one is filled; typed values, rows not from a PO, qty 0 are left alone", got == want, str(got))


def test_script_installed():
    erp.login()
    s = (erp.doc("Client Script", "TEST-Purchase Receipt bonus").get("data") or {}).get("script", "")
    check("receipt Client Script carries the pre-fill rule and runs it once per new row (refresh of an unsaved receipt)",
          "function zkPoPrefill" in s and "zkPoPrefill(" in s.split("function po_prefill")[-1] and "is_new()" in s, "")


def _po(title, items):
    with vp.as_user("test-shopadmin@example.com"):
        r = erp.create("Purchase Order", {"supplier": "TEST-Supplier", "company": "Test Pharmacy", "title": title, "schedule_date": "2026-12-20", "items": items})
        assert "data" in r, r
        name = r["data"]["name"]
        x = vp._act("Purchase Order", name, "Send for Approval")
        assert "_error" not in x, x
    with vp.as_user("test-approver@example.com"):
        x = vp._act("Purchase Order", name, "Approve")
        assert "_error" not in x, x
    return name


def _open_from_po(po):
    scr.ab("open", f"http://127.0.0.1:8080/desk/purchase-order/{po}")
    scr.ab("wait", "--load", "networkidle")
    scr.ab("wait", "2000")
    scr.ab("eval", f'frappe.model.open_mapped_doc({{method: "{MK}", source_name: "{po}"}})')
    for _ in range(10):  # the mapped receipt is ready when its form is on screen with its rows
        scr.ab("wait", "1500")
        if val('!!(window.cur_frm && cur_frm.doctype==="Purchase Receipt" && cur_frm.doc.items && cur_frm.doc.items.length)'):
            break
    scr.ab("wait", "2500")  # let the form's own scripts finish


ROWS = 'JSON.stringify(cur_frm.doc.items.map(r=>({n:r.name,item:r.item_code,uom:r.uom,qty:r.qty,rate:r.rate,amount:r.amount,paid:r.custom_paid_qty,bonus:r.custom_bonus_qty,bill:r.custom_bill_rate})))'


def val(expr):
    """One value from the page: wrapped in an array so strings and booleans both come back as JSON."""
    out = scr.js(f"JSON.stringify([{expr}])")
    return out[0] if isinstance(out, list) and out else None


def rows():
    out = scr.js(ROWS)
    return out if isinstance(out, list) else []


def first(r, *keys):
    return tuple(r[0].get(k) for k in keys) if r else None


def test_invoice_carries_the_numbers():
    """One submitted receipt is kept for good (a submitted receipt has ledger entries and cannot be deleted): made once, reused on later runs."""
    tag = "TEST-po-prefill-fixed"
    rec = erp.get("Purchase Receipt", fields=["name"], filters=[["remarks", "=", tag], ["docstatus", "=", 1]])["data"]
    if not rec:
        po = _po(tag, [{"item_code": "TEST-ITEM-A", "qty": 10, "rate": 8, "warehouse": "Stores - TP", "schedule_date": "2026-12-20", "manufacturer": MAKER}])
        d = erp.call("POST", "/api/method/" + MK, {"source_name": po})["message"]
        it = d["items"][0]
        it.update({"qty": 7, "received_qty": 7, "rate": 9, "price_list_rate": 9, "rate_with_margin": 9, "amount": 63, "custom_paid_qty": 7, "custom_bonus_qty": 0, "custom_bill_rate": 9})
        d["remarks"] = tag
        r = erp.create("Purchase Receipt", d)
        assert "data" in r, r
        assert "_error" not in erp.submit("Purchase Receipt", r["data"]["name"])
        rec = [{"name": r["data"]["name"]}]
    inv = erp.call("POST", "/api/method/erpnext.stock.doctype.purchase_receipt.purchase_receipt.make_purchase_invoice", {"source_name": rec[0]["name"]}).get("message", {})
    it = (inv.get("items") or [{}])[0]
    check("Purchase Invoice made from a receipt (7 paid x Rs 9) carries Purchase qty 7, bonus 0, Rate 9, Qty 7, Amount 63",
          (it.get("custom_paid_qty"), it.get("custom_bonus_qty"), it.get("custom_bill_rate"), it.get("qty"), it.get("rate"), it.get("amount")) == (7, 0, 9, 7, 9, 63), str(it)[:200])


def _scrap(receipts, pos):
    """Delete this run's scratch drafts and orders (nothing was submitted on them, so no ledger entries)."""
    q = urllib.parse.quote
    for n in receipts:
        erp.call("DELETE", f"/api/resource/Purchase%20Receipt/{q(n)}")
    for n in pos:
        erp.call("POST", "/api/method/frappe.client.cancel", {"doctype": "Purchase Order", "name": n})
        erp.call("DELETE", f"/api/resource/Purchase%20Order/{q(n)}")


def main():
    if not scr.AB:
        sys.exit("agent-browser not found")
    test_rule_node()
    test_script_installed()
    erp.login()
    vp._mfr(MAKER)
    test_invoice_carries_the_numbers()
    tag = "TEST-po-prefill"
    saved_receipts = []
    po_a = _po(tag, [{"item_code": "TEST-ITEM-A", "qty": 10, "rate": 8, "warehouse": "Stores - TP", "schedule_date": "2026-12-20", "manufacturer": MAKER}])
    po_box = _po(tag + "-box", [{"item_code": "TEST-UNIT-MED", "uom": "Box", "qty": 3, "rate": 900, "warehouse": "Stores - TP", "schedule_date": "2026-12-20", "manufacturer": MAKER}])
    try:
        scr.login()
        # 1 receipt from a PO
        _open_from_po(po_a)
        r = rows()
        check("receipt made from the PO: Purchase qty = 10, Rate (bill) = 8, bonus 0, Qty 10, Rate 8, Amount 80",
              len(r) == 1 and (r[0]["paid"], r[0]["bill"], r[0]["bonus"], r[0]["qty"], r[0]["rate"], r[0]["amount"]) == (10, 8, 0, 10, 8, 80), str(r))
        # 2 edit qty and rate, save
        n = r[0]["n"] if r else ""
        scr.ab("eval", f'(()=>{{const c="Purchase Receipt Item";frappe.model.set_value(c,"{n}","custom_paid_qty",7);frappe.model.set_value(c,"{n}","custom_bill_rate",9);'
                       f'cur_frm.doc.remarks="{tag}";}})()')
        scr.ab("wait", "1500")
        r = rows()
        check("after editing Purchase qty 7 and Rate 9: Qty 7, Rate 9, Amount 63 (the PO numbers do not come back)",
              first(r,"paid","bill","qty","rate","amount") == (7, 9, 7, 9, 63), str(r))
        scr.ab("eval", "cur_frm.save()")
        scr.ab("wait", "4000")
        name = val("cur_frm.doc.name")
        saved = isinstance(name, str) and not name.startswith("new-")
        check("the edited receipt saves", saved, str(name))
        if saved:
            saved_receipts.append(name)
        r = rows()
        check("after save the edit stays (7 x 9 = 63, not the PO's 10 x 8)", bool(r) and first(r,"paid","bill","qty","rate","amount") == (7, 9, 7, 9, 63), str(r))
        # 3 reopen
        scr.ab("open", f"http://127.0.0.1:8080/desk/purchase-receipt/{name}")
        scr.ab("wait", "--load", "networkidle")
        scr.ab("wait", "3000")
        scr.ab("eval", "cur_frm.refresh()")
        scr.ab("wait", "1500")
        r = rows()
        check("reopened and refreshed: still 7 x 9 = 63", bool(r) and first(r,"paid","bill","qty","rate","amount") == (7, 9, 7, 9, 63), str(r))
        db = erp.doc("Purchase Receipt", name)["data"]["items"][0] if saved else {}
        check("saved row in the database: paid 7, bonus 0, bill rate 9, qty 7, rate 9, amount 63",
              (db.get("custom_paid_qty"), db.get("custom_bonus_qty"), db.get("custom_bill_rate"), db.get("qty"), db.get("rate"), db.get("amount")) == (7, 0, 9, 7, 9, 63), str(db)[:200])
        # 5 bonus typed by hand, on a receipt from the kept PO that is already 7 of 10 received (only 3 are pending)
        po_part = erp.get("Purchase Order", fields=["name"], filters=[["title", "=", "TEST-po-prefill-fixed"], ["docstatus", "=", 1]])["data"][0]["name"]
        _open_from_po(po_part)
        r = rows()
        check("receipt from a PO that is 7 of 10 received is pre-filled with what is still pending (3 at Rs 8)",
              len(r) == 1 and (r[0]["paid"], r[0]["bill"], r[0]["qty"]) == (3, 8, 3), str(r))
        n = r[0]["n"] if r else ""
        scr.ab("eval", f'frappe.model.set_value("Purchase Receipt Item","{n}","custom_bonus_qty",2)')
        scr.ab("wait", "1500")
        r = rows()
        check("bonus 2 typed by hand: Qty = paid + bonus = 5, Rate = 3 x 8 / 5 = 4.8, Amount 24",
              first(r,"paid","bonus","qty","rate","amount") == (3, 2, 5, 4.8, 24), str(r))
        # 6 PO in Box stays in Box
        _open_from_po(po_box)
        r = rows()
        check("PO in Box: receipt row stays in Box, Purchase qty 3, Rate 900, Qty 3, Amount 2700",
              len(r) == 1 and (r[0]["uom"], r[0]["paid"], r[0]["bill"], r[0]["qty"], r[0]["rate"], r[0]["amount"]) == ("Box", 3, 900, 3, 900, 2700), str(r))
        # 7 the validate refusal for Purchase qty 0 stays
        n = r[0]["n"] if r else ""
        scr.ab("eval", f'(()=>{{frappe.model.set_value("Purchase Receipt Item","{n}","custom_paid_qty",0);cur_frm.save();}})()')
        scr.ab("wait", "2500")
        still_new = val("!!cur_frm.is_new()")
        check("Purchase qty 0 is still refused on save", still_new is True, str(still_new))
        r = rows()
        check("and the PO numbers are not put back after the user cleared the qty", bool(r) and r[0]["paid"] in (0, None), str(r))
    finally:
        scr.ab("close")
        _scrap(saved_receipts, [po_a, po_box])
    print(f"{sum(RESULTS)}/{len(RESULTS)} passed")
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == "__main__":
    with runlock.hold("verify_po_prefill"):
        main()
