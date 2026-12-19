import os, sys, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp, setup_purchasing as sp, runlock

RESULTS = []


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    return ok


def test_undo_works():
    import tempfile, json
    tmp = os.path.join(tempfile.mkdtemp(), "m.json")
    json.dump({"created": []}, open(tmp, "w"))
    os.environ["PURCHASING_MANIFEST"] = tmp
    sp.ensure_custom_field("Supplier", "custom_test_undo", fieldtype="Data", label="Test undo")
    check("field created", bool(erp.doc("Custom Field", "Supplier-custom_test_undo").get("data")))
    import subprocess
    subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "undo_purchasing.py")], check=True, capture_output=True, env={**os.environ})
    del os.environ["PURCHASING_MANIFEST"]
    gone = "_error" in erp.doc("Custom Field", "Supplier-custom_test_undo")
    check("undo removes the field", gone)


def test_batch_typed_new_rejected():
    r = erp.create("Purchase Receipt", {"supplier": "TEST-Supplier", "company": "Test Pharmacy", "items": [{
        "item_code": "TEST-ITEM-A", "qty": 1, "rate": 8, "warehouse": "Stores - TP",
        "use_serial_batch_fields": 1, "batch_no": "TEST-NOT-CREATED"}]})
    check("typed new batch on a row is refused", r.get("_error") == 417, str(r.get("msg", ""))[:80])


def test_batch_precreated_receipt():
    d = erp.doc("Purchase Receipt", "MAT-PRE-2026-00007")["data"]
    b = erp.doc("Batch", "TEST-B-1")["data"]
    bins = erp.get("Stock Ledger Entry", fields=["actual_qty"], filters=[["voucher_no", "=", "MAT-PRE-2026-00007"], ["is_cancelled", "=", 0]])["data"]
    check("receipt with a pre-created batch submitted, stock 100, expiry on batch",
          d["docstatus"] == 1 and bins[0]["actual_qty"] == 100 and str(b["expiry_date"]) == "2027-06-30" == "2027-06-30")


def test_same_batch_two_items_refused():
    r = erp.create("Batch", {"batch_id": "TEST-B-1", "item": "TEST-ITEM-B", "expiry_date": "2027-03-31"})
    check("same batch code on a second medicine is refused", r.get("_error") == 409)


ROW_ALL = ["custom_generic_name", "custom_batch_code", "custom_expiry_date", "custom_paid_qty", "custom_bonus_qty",
           "custom_bill_rate", "custom_shelf_no", "custom_expiry_return", "custom_return_months", "custom_mrp_strip", "custom_mrp_piece"]
FIELDS = {
    "Supplier": ["custom_dda_no"],
    "Purchase Order": ["custom_supplier_dda_no"], "Purchase Receipt": ["custom_supplier_dda_no"], "Purchase Invoice": ["custom_supplier_dda_no"],
    "Item": ["custom_generic_name", "custom_shelf_no", "custom_expiry_return", "custom_return_months"],
    "Purchase Order Item": ["custom_generic_name"],
    "Purchase Receipt Item": ROW_ALL, "Purchase Invoice Item": ROW_ALL,
}


def meta(doctype):
    m = erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": doctype})
    return next(d for d in m["docs"] if d["name"] == doctype)


def test_fields_exist():
    for dt, names in FIELDS.items():
        have = {f["fieldname"] for f in meta(dt)["fields"]}
        missing = [n for n in names if n not in have]
        check(f"{dt} has its custom fields", not missing, "missing " + ",".join(missing))


def test_receipt_grid():
    cols = [f["fieldname"] for f in meta("Purchase Receipt Item")["fields"] if f.get("in_list_view")]
    want = ["item_code", "custom_batch_code", "custom_expiry_date", "custom_paid_qty", "custom_bonus_qty", "custom_bill_rate", "uom", "amount", "warehouse"]
    check("receipt table shows exactly 9 columns (Product Name, batch, expiry, Purchase qty, Bonus qty, Rate, Unit, Amount, Warehouse; no Item Name column; MRP and shelf are in the pop-up)", sorted(cols) == sorted(want), str(cols))


def test_order_grid():
    fields = meta("Purchase Order Item")["fields"]
    cols = [f["fieldname"] for f in fields if f.get("in_list_view")]
    want = ["item_code", "manufacturer", "qty", "rate", "amount", "uom"]
    check("order table shows exactly: Product Name, Manufacturer, Qty, Unit, Rate, Amount (pieces per unit is in the pop-up; no Required By or Target Warehouse column; the user, 2026-12-04)", sorted(cols) == sorted(want), str(cols))
    lab = next(x for x in fields if x["fieldname"] == "item_code").get("label")
    check("order table first column is labelled Product Name", lab == "Product Name", str(lab))


def test_item_search_finds_generic_name():
    r = erp.call("GET", "/api/method/frappe.desk.search.search_link", params={"doctype": "Item", "txt": "Paracetamol 500 mg", "page_length": 10})
    hits = [x["value"] for x in r.get("message", [])]
    check("typing the generic name finds the medicine in the item picker", "TEST-Crocin Advance 500 - GSK" in hits, str(hits))
    lab = next(x for x in meta("Purchase Receipt Item")["fields"] if x["fieldname"] == "item_code").get("label")
    check("receipt table first column is labelled Product Name", lab == "Product Name", str(lab))
    for dt in ("Purchase Order Item", "Purchase Receipt Item", "Purchase Invoice Item", "Sales Invoice Item"):
        fs = meta(dt)["fields"]
        f = next(x for x in fs if x["fieldname"] == "item_name")
        lab = next(x for x in fs if x["fieldname"] == "item_code").get("label")
        check(f"{dt}: the picker column is headed Product Name and there is no Item Name column", lab == "Product Name" and not f.get("in_list_view"), f"label={lab} item_name in_list_view={f.get('in_list_view')}")


def test_item_links_show_product_name():
    m = meta("Item")
    check("Item links show the Product Name (title field item_name); brand.js makes grid cells name-only (scripts/verify_item_links_screen.py)",
          m.get("show_title_field_in_link") == 1 and m.get("title_field") == "item_name",
          f"title_field={m.get('title_field')} show={m.get('show_title_field_in_link')}")


def test_item_groups_and_generic_rule():
    for g in ("Medicine", "Other (non-medicine)"):
        check(f"Item Group {g} exists", bool(erp.doc("Item Group", g).get("data")))
    f = next(x for x in meta("Item")["fields"] if x["fieldname"] == "item_name")
    check("Product Name (item_name) is required for every group (the server also refuses a blank one: test_item_product_name_rules)", f.get("reqd") == 1, str(f.get("reqd")))
    ex = erp.get("Item", fields=["name"], filters=[["item_name", "=", "TEST-Bandage 5cm"]])["data"]
    if not ex:
        r = erp.create("Item", {"item_name": "TEST-Bandage 5cm", "item_group": "Other (non-medicine)", "stock_uom": "Nos", "is_stock_item": 1, "has_batch_no": 0})
        check("a bandage (Other group) saves with no generic name", "data" in r, str(r.get("msg", ""))[:90])
        ex = [{"name": r["data"]["name"]}] if "data" in r else []
    if not ex:
        return
    code = ex[0]["name"]
    got = erp.get("Purchase Receipt", fields=["name"], filters=[["remarks", "=", "TEST-bandage"], ["docstatus", "=", 1]])["data"]
    if not got:
        r = erp.create("Purchase Receipt", {"supplier": "TEST-Supplier", "company": "Test Pharmacy", "remarks": "TEST-bandage", "items": [{
            "item_code": code, "qty": 20, "received_qty": 20, "rate": 10, "warehouse": "Stores - TP", "custom_paid_qty": 20, "custom_bonus_qty": 0, "custom_bill_rate": 10}]})
        ok = "data" in r and "_error" not in erp.submit("Purchase Receipt", r["data"]["name"])
        check("a bandage receipt with no batch, expiry or generic name submits", ok, str(r.get("msg", ""))[:120])
        got = erp.get("Purchase Receipt", fields=["name"], filters=[["remarks", "=", "TEST-bandage"], ["docstatus", "=", 1]])["data"]
    docs = _mismatch_docs()
    check("the bandage receipt is not flagged by the Bonus Mismatch report", bool(got) and docs is not None and got[0]["name"] not in docs)


def _mfr(name):
    if not erp.doc("Manufacturer", name).get("data"):
        r = erp.create("Manufacturer", {"short_name": name, "full_name": name})
        assert "_error" not in r, r


def test_manufacturer_all_makers_dropdown():
    for dt in ("Purchase Order", "Purchase Receipt", "Purchase Invoice"):
        names = erp.get("Client Script", fields=["script"], filters=[["dt", "=", dt], ["name", "like", "TEST-% manufacturer"]])["data"]
        ok = bool(names) and "frm.set_query('manufacturer', 'items'" in names[0]["script"]
        check(f"{dt}: Manufacturer dropdown lists all manufacturers (script present)", ok)
    for dt in ("Purchase Order Item", "Purchase Receipt Item", "Purchase Invoice Item"):
        f = next(x for x in meta(dt)["fields"] if x["fieldname"] == "manufacturer")
        check(f"{dt}: manufacturer is a visible link to Manufacturer", f["fieldtype"] == "Link" and f["options"] == "Manufacturer" and not f.get("hidden"))


def test_item_has_visible_manufacturer():
    fields = meta("Item")["fields"]
    names = [f["fieldname"] for f in fields]
    f = next(x for x in fields if x["fieldname"] == "default_item_manufacturer")
    check("Item has an editable field labelled Manufacturer", f.get("label") == "Manufacturer" and not f.get("read_only") and not f.get("hidden"), f"label={f.get('label')} ro={f.get('read_only')}")
    check("Manufacturer sits next to the names on the medicine record (before Item Group)",
          names.index("default_item_manufacturer") < names.index("item_group"), str(names[:10]))


def test_line_takes_item_manufacturer():
    _mfr("TEST-Maker B")
    erp.update("Item", "TEST-ITEM-B", {"default_item_manufacturer": "TEST-Maker B"})
    for dt in ("Purchase Order", "Purchase Receipt", "Purchase Invoice"):
        args = {"item_code": "TEST-ITEM-B", "company": "Test Pharmacy", "doctype": dt, "supplier": "TEST-Supplier", "currency": "NPR", "conversion_rate": 1,
                "buying_price_list": "Standard Buying", "price_list_currency": "NPR", "plc_conversion_rate": 1, "qty": 1, "transaction_date": "2026-12-02", "name": "new-x"}
        r = erp.call("POST", "/api/method/erpnext.stock.get_item_details.get_item_details", {"ctx": args})
        check(f"{dt} line fills the maker from the medicine record", r.get("message", {}).get("manufacturer") == "TEST-Maker B", str(r)[:150])


def test_manufacturer_follows_the_chain():
    _mfr("TEST-Maker A")
    po = erp.get("Purchase Order", fields=["name"], filters=[["title", "=", "TEST-mfr"], ["docstatus", "=", 1]])["data"]
    if po:
        po = po[0]["name"]
    else:
        with as_user("test-shopadmin@example.com"):
            r = erp.create("Purchase Order", {"supplier": "TEST-Supplier", "company": "Test Pharmacy", "title": "TEST-mfr", "schedule_date": "2026-12-20",
                "items": [{"item_code": "TEST-ITEM-A", "qty": 10, "rate": 8, "warehouse": "Stores - TP", "schedule_date": "2026-12-20", "manufacturer": "TEST-Maker A"}]})
            assert "data" in r, r
            po = r["data"]["name"]
            assert "_error" not in _act("Purchase Order", po, "Send for Approval")
        with as_user("test-approver@example.com"):
            assert "_error" not in _act("Purchase Order", po, "Approve")
    check("manufacturer is kept on the PO line", erp.doc("Purchase Order", po)["data"]["items"][0].get("manufacturer") == "TEST-Maker A")
    rec = erp.get("Purchase Receipt", fields=["name"], filters=[["remarks", "=", "TEST-mfr"], ["docstatus", "=", 1]])["data"]
    if rec:
        rec = rec[0]["name"]
    else:
        d = erp.call("POST", "/api/method/erpnext.buying.doctype.purchase_order.purchase_order.make_purchase_receipt", {"source_name": po})["message"]
        check("manufacturer is copied from the PO to the receipt", d["items"][0].get("manufacturer") == "TEST-Maker A", str(d["items"][0].get("manufacturer")))
        b = _batch("TEST-ITEM-A", "MFR-1", "2028-01-31")
        d["items"][0].update({"use_serial_batch_fields": 1, "batch_no": b, "custom_batch_code": "MFR-1", "custom_expiry_date": "2028-01-31",
                              "custom_paid_qty": 10, "custom_bonus_qty": 0, "custom_bill_rate": 8})
        d["remarks"] = "TEST-mfr"
        r = erp.create("Purchase Receipt", d)
        assert "data" in r, r
        assert "_error" not in erp.submit("Purchase Receipt", r["data"]["name"])
        rec = r["data"]["name"]
    check("manufacturer is kept on the submitted receipt", erp.doc("Purchase Receipt", rec)["data"]["items"][0].get("manufacturer") == "TEST-Maker A")
    inv = erp.call("POST", "/api/method/erpnext.stock.doctype.purchase_receipt.purchase_receipt.make_purchase_invoice", {"source_name": rec})
    check("manufacturer is copied from the receipt to the invoice", inv.get("message", {}).get("items", [{}])[0].get("manufacturer") == "TEST-Maker A", str(inv)[:120])


def test_item_code_is_automatic():
    st = erp.doc("Stock Settings", "Stock Settings")["data"].get("item_naming_by")
    check("Item Code is automatic (Item Naming By = Naming Series)", st == "Naming Series", str(st))
    name = "TEST-Auto Code Medicine 1"  # looked up by its unique Product Name, never by code
    ex = erp.get("Item", fields=["name"], filters=[["item_name", "=", name]])["data"]
    if not ex:
        r = erp.create("Item", {"item_code": "TEST-FIXED-CODE-IGNORED", "item_group": "Medicine", "item_name": name, "stock_uom": "Nos", "is_stock_item": 0})
        check("a medicine saves with a Product Name", "data" in r, str(r.get("msg", ""))[:100])
        ex = [{"name": r["data"]["name"]}] if "data" in r else []
    code = ex[0]["name"] if ex else ""
    check("the code is made by the series (STO-ITEM-...), a code sent by API is ignored", code.startswith("STO-ITEM-") and code != "TEST-FIXED-CODE-IGNORED", code)
    # the old "same brand + maker cannot be entered twice" rule rested on a typed code; the new duplicate rule (Product Name + Manufacturer) is Piece A2


def test_invoice_list_shows_payment_status():
    d = erp.doc("Workflow", "TEST-Purchase Invoice Approval")["data"]
    ap = next(x for x in d["states"] if x["state"] == "Approved")
    check("approved invoices show Paid/Unpaid in the list (Approved step does not override status)", ap.get("avoid_status_override") == 1)


def test_invoice_grid_shows_bill_rate():
    cols = [f["fieldname"] for f in meta("Purchase Invoice Item")["fields"] if f.get("in_list_view")]
    check("invoice table shows paid qty, bonus qty and bill rate", all(c in cols for c in ("custom_paid_qty", "custom_bonus_qty", "custom_bill_rate")), str(cols))


def _draft_receipt(paid, bonus, bill, qty, rate):
    r = erp.create("Purchase Receipt", {"supplier": "TEST-Supplier", "company": "Test Pharmacy", "remarks": "TEST-verify (scratch draft)", "items": [{
        "item_code": "TEST-ITEM-A", "qty": qty, "rate": rate, "warehouse": "Stores - TP", "use_serial_batch_fields": 1, "batch_no": "TEST-B-1",
        "custom_paid_qty": paid, "custom_bonus_qty": bonus, "custom_bill_rate": bill}]})
    assert "data" in r, r
    return r["data"]


def _mismatch_docs():
    r = erp.call("GET", "/api/method/frappe.desk.query_report.run", params={"report_name": "TEST-Bonus Mismatch", "filters": {}})
    return {(row[0] if isinstance(row, list) else row.get("document")) for row in r.get("message", {}).get("result", [])} if "_error" not in r else None


def _drop(doctype, name):
    erp.call("DELETE", f"/api/resource/{urllib.parse.quote(doctype)}/{urllib.parse.quote(name)}")  # scratch draft made by this test only


def test_bonus_scenario_S():
    d = _draft_receipt(100, 10, 8, 110, 7.2727)
    row = d["items"][0]
    check("scenario S: 110 units at 7.2727 = amount 800.00", round(row["amount"], 2) == 800.00, f"amount={row['amount']}")
    docs = _mismatch_docs()
    check("scenario S: not in mismatch report", docs is not None and d["name"] not in docs)
    _drop("Purchase Receipt", d["name"])


def test_bonus_zero():
    d = _draft_receipt(100, 0, 8, 100, 8)
    docs = _mismatch_docs()
    check("bonus 0: amount 800.00 and not in mismatch report", round(d["items"][0]["amount"], 2) == 800.00 and docs is not None and d["name"] not in docs)
    _drop("Purchase Receipt", d["name"])


def test_bonus_mismatch_detected():
    d = _draft_receipt(100, 10, 8, 105, 7.2727)
    docs = _mismatch_docs()
    check("qty 105 with paid 100 + bonus 10 is listed", docs is not None and d["name"] in docs)
    _drop("Purchase Receipt", d["name"])


import contextlib, http.cookiejar, urllib.request, json as _json


@contextlib.contextmanager
def as_user(usr, pwd=None):
    pwd = pwd or erp.test_password()
    old = erp.op
    erp.op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    try:
        r = erp.call("POST", "/api/method/login", {"usr": usr, "pwd": pwd})
        assert r.get("message") == "Logged In", (usr, r)
        yield
    finally:
        erp.op = old


def _new_po(title):
    r = erp.create("Purchase Order", {"supplier": "TEST-Supplier", "company": "Test Pharmacy", "title": title,
        "schedule_date": "2026-12-20", "items": [{"item_code": "TEST-ITEM-A", "qty": 10, "rate": 8, "warehouse": "Stores - TP", "schedule_date": "2026-12-20"}]})
    assert "data" in r, r
    return r["data"]["name"]


def _act(doctype, name, action):
    d = erp.doc(doctype, name)["data"]
    return erp.call("POST", "/api/method/frappe.model.workflow.apply_workflow", {"doc": d, "action": action})


def test_one_active_workflow_each():
    w = erp.get("Workflow", fields=["name", "document_type"], filters=[["is_active", "=", 1]])["data"]
    by = {}
    for x in w:
        by.setdefault(x["document_type"], []).append(x["name"])
    check("one active workflow each on PO and PI, none on receipt",
          len(by.get("Purchase Order", [])) == 1 and len(by.get("Purchase Invoice", [])) == 1 and "Purchase Receipt" not in by, str(by))


def test_receipt_required():
    v = erp.doc("Buying Settings", "Buying Settings")["data"].get("pr_required")
    check("Buying Settings: Purchase Receipt Required = Yes", v == "Yes", f"pr_required={v}")
    r = erp.create("Purchase Invoice", {"supplier": "TEST-Supplier", "company": "Test Pharmacy", "bill_no": "TEST-NOREC-1", "bill_date": "2026-12-01",
                                        "remarks": "TEST-no-receipt", "items": [{"item_code": "TEST-ITEM-A", "qty": 1, "rate": 8}]})
    if "data" in r:
        _drop("Purchase Invoice", r["data"]["name"])  # scratch draft made by this test only
    check("invoice for a stock item with no receipt is refused", "_error" in r and "Purchase Receipt Required" in str(r.get("msg")), str(r.get("msg", "saved"))[:90])


def _scratch_item(made, name, maker=None, group="Other (non-medicine)", generic=None):
    b = {"item_name": name, "item_group": group, "stock_uom": "Nos", "is_stock_item": 0}
    if maker:
        b["default_item_manufacturer"] = maker
    if generic is not None:
        b["custom_generic_name"] = generic
    r = erp.create("Item", b)
    if "data" in r:
        made.append(r["data"]["name"])
    return r


def test_item_product_name_rules():
    fs = {x["fieldname"]: x for x in meta("Item")["fields"]}
    med = "eval:doc.item_group=='Medicine'"
    check("Item form: Item Name is relabelled Product Name and is required for every item", fs["item_name"].get("label") == "Product Name" and fs["item_name"].get("reqd") == 1,
          f"label={fs['item_name'].get('label')} reqd={fs['item_name'].get('reqd')}")
    g = fs["custom_generic_name"]
    check("Generic Name is shown and required only for Medicine (depends_on, mandatory_depends_on)", g.get("label") == "Generic Name" and not g.get("hidden") and g.get("depends_on") == med and g.get("mandatory_depends_on") == med,
          f"{g.get('label')} hidden={g.get('hidden')} dep={g.get('depends_on')} mand={g.get('mandatory_depends_on')}")
    m = fs["default_item_manufacturer"]
    check("Manufacturer is required only for Medicine (form rule)", m.get("mandatory_depends_on") == med, str(m.get("mandatory_depends_on")))
    made = []
    for mk in ("TEST-A2 Maker X", "TEST-A2 Maker Y"):
        if not erp.doc("Manufacturer", mk).get("data"):
            erp.create("Manufacturer", {"short_name": mk, "full_name": mk})
    X, Y = "TEST-A2 Maker X", "TEST-A2 Maker Y"
    try:
        check("a blank Product Name is refused (API too)", "_error" in _scratch_item(made, "   ", X), "")
        a = _scratch_item(made, "TEST-A2 Crocin 500", X)
        check("a new item saves", "data" in a, str(a.get("msg", ""))[:90])
        check("same Product Name + same maker is refused", "_error" in _scratch_item(made, "TEST-A2 Crocin 500", X), "")
        check("same Product Name with a different maker is allowed", "data" in _scratch_item(made, "TEST-A2 Crocin 500", Y), "")
        check("case and spaces do not make a new name (' test-a2 CROCIN 500 ' + same maker refused)", "_error" in _scratch_item(made, " test-a2 CROCIN 500 ", X), "")
        check("two items with the same Product Name and no maker: the second is refused", "data" in _scratch_item(made, "TEST-A2 No Maker") and "_error" in _scratch_item(made, "TEST-A2 No Maker"), "")
        check("no maker vs a maker is allowed", "data" in _scratch_item(made, "TEST-A2 No Maker", X), "")
        check("Product Name equal to Generic Name is allowed", "data" in _scratch_item(made, "TEST-A2 Same Gen", X, "Medicine", "TEST-A2 Same Gen"), "")
        if "data" in a:
            r = erp.update("Item", a["data"]["name"], {"description": "TEST-A2 edited"})
            check("editing an item does not collide with itself", "_error" not in r, str(r.get("msg", ""))[:90])
        y = erp.get("Item", fields=["name"], filters=[["item_name", "=", "TEST-A2 Crocin 500"], ["default_item_manufacturer", "=", Y]])["data"]
        if y:
            check("changing the maker so that it matches another item is refused", "_error" in erp.update("Item", y[0]["name"], {"default_item_manufacturer": X}), "")
        gen = _scratch_item(made, "TEST-A2 Gen Clear", X, "Medicine", "TEST-A2 generic")
        if "data" in gen:
            r = erp.update("Item", gen["data"]["name"], {"item_group": "Other (non-medicine)"})
            check("moving an item out of Medicine clears its Generic Name", "_error" not in r and not (erp.doc("Item", gen["data"]["name"])["data"].get("custom_generic_name")), "")
        non = _scratch_item(made, "TEST-A2 No Generic", X, "Other (non-medicine)", "TEST-A2 should vanish")
        check("a Generic Name sent for a non-Medicine item is not kept", "data" in non and not non["data"].get("custom_generic_name"), "")
    finally:
        for n in made:
            _drop("Item", n)  # scratch items made by this test only
        for mk in (X, Y):
            erp.call("DELETE", "/api/resource/Manufacturer/" + urllib.parse.quote(mk))  # made by this test only
        left = erp.get("Item", fields=["name"], filters=[["item_name", "like", "%TEST-A2%"]])["data"]
        check("no TEST-A2 scratch item is left behind", not left, str(left))


def test_item_swap_and_undo():
    import json, subprocess
    here = os.path.dirname(os.path.abspath(__file__))
    mp = os.path.join(here, "item_swap_manifest.json")
    check("the swap manifest exists and holds every old value before anything was changed", os.path.exists(mp), mp)
    if not os.path.exists(mp):
        return
    m = json.load(open(mp))
    old = {x["item"]: x for x in m["items"]}
    check("manifest lists the 18 TEST- items and records item_name, generic name and maker for each", len(old) >= 18 and all({"item_name", "custom_generic_name", "default_item_manufacturer"} <= set(x["old"]) for x in old.values()), str(len(old)))
    a = old.get("TEST-ITEM-A", {}).get("old", {})
    check("the old Generic Name of TEST-ITEM-A (a non-Medicine item that ends blank) is in the manifest", a.get("custom_generic_name") == "Tab Paracetamol 500 mg", str(a))
    now = {i["name"]: i for i in erp.get("Item", fields=["name", "item_name", "item_group", "custom_generic_name", "default_item_manufacturer"], limit_page_length=500)["data"]}
    test_items = [n for n in now if n.startswith("TEST-")]
    check("every TEST- item: Product Name is the old code text and the maker is set (TEST-Maker unless it had one)",
          all(now[n]["item_name"] == n and now[n]["default_item_manufacturer"] for n in test_items), "")
    check("a Medicine item got its old item name as Generic Name; a non-Medicine item ends with a blank Generic Name",
          all((now[n]["custom_generic_name"] == old[n]["old"]["item_name"]) if now[n]["item_group"] == "Medicine" else not now[n]["custom_generic_name"] for n in test_items if n in old), "")
    from collections import Counter
    dup = [k for k, c in Counter(((i["item_name"] or "").strip().lower(), (i["default_item_manufacturer"] or "").strip().lower()) for i in now.values()).items() if c > 1]
    check("after the swap no two items share Product Name + maker", not dup, str(dup))
    r = subprocess.run([sys.executable, "-I", os.path.join(here, "swap_items.py"), "--undo"], capture_output=True, text=True)
    back = {i["name"]: i for i in erp.get("Item", fields=["name", "item_name", "custom_generic_name", "default_item_manufacturer"], limit_page_length=500)["data"]}
    try:
        check("undo puts back item_name, generic name and maker of every item (including the generic names that the new rule blanks)",
              r.returncode == 0 and all(back[n]["item_name"] == o["old"]["item_name"] and (back[n]["custom_generic_name"] or None) == (o["old"]["custom_generic_name"] or None)
                                        and (back[n]["default_item_manufacturer"] or None) == (o["old"]["default_item_manufacturer"] or None) for n, o in old.items()), r.stderr[-200:])
    finally:
        r2 = subprocess.run([sys.executable, "-I", os.path.join(here, "swap_items.py"), "--apply"], capture_output=True, text=True)
        check("applying the swap again gives the same result", r2.returncode == 0, r2.stderr[-200:])


def test_submit_only_for_approvers():
    for dt, approver in (("Purchase Order", "Purchase Approver"), ("Purchase Invoice", "Accounts Approver")):
        rows = erp.call("GET", "/api/method/frappe.core.page.permission_manager.permission_manager.get_permissions", params={"doctype": dt}).get("message", [])
        who = sorted({x["role"] for x in rows if x.get("permlevel") == 0 and x.get("submit")})
        check(f"{dt}: only the approver role can submit", who == [approver], str(who))
    with as_user("test-shopadmin@example.com"):
        name = _new_po("TEST-verify-draft")
        r = erp.call("GET", "/api/method/frappe.client.has_permission", params={"doctype": "Purchase Order", "docname": name, "perm_type": "submit"})
        check("a purchaser cannot submit a PO directly", "_error" not in r and not r.get("message", {}).get("has_permission"), str(r)[:90])
        erp.call("DELETE", "/api/resource/Purchase%20Order/" + urllib.parse.quote(name))  # scratch draft made by this test


def test_approver_moves_po():
    if not erp.get("Workflow", filters=[["is_active", "=", 1], ["document_type", "=", "Purchase Order"]]).get("data"):
        check("PO approval path works", False, "no active PO workflow yet")
        return
    ex = erp.get("Purchase Order", fields=["name", "docstatus"], filters=[["title", "=", "TEST-verify-approved"]])["data"]
    if ex:
        name = ex[0]["name"]
    else:
        with as_user("test-shopadmin@example.com"):
            name = _new_po("TEST-verify-approved")
            r = _act("Purchase Order", name, "Send for Approval")
            check("purchaser sends PO for approval", "_error" not in r, str(r)[:100])
        with as_user("test-approver@example.com"):
            r = _act("Purchase Order", name, "Approve")
            check("approver approves PO", "_error" not in r, str(r)[:100])
    d = erp.doc("Purchase Order", name)["data"]
    check("PO is submitted and Approved", d["docstatus"] == 1 and d.get("workflow_state") == "Approved", f"{name} {d['docstatus']} {d.get('workflow_state')}")


def scenario_s_receipt():
    """Receipt for scenario S (PO TEST-chain, 100 paid + 10 bonus at Rs8, Rs100 discount, VAT 13%). Built once, then reused."""
    ex = erp.get("Purchase Receipt", fields=["name"], filters=[["remarks", "=", "TEST-scenario-S"], ["docstatus", "=", 1]])["data"]
    if ex:
        return ex[0]["name"]
    po = erp.get("Purchase Order", fields=["name"], filters=[["title", "=", "TEST-chain"]])["data"][0]["name"]
    d = erp.call("POST", "/api/method/erpnext.buying.doctype.purchase_order.purchase_order.make_purchase_receipt", {"source_name": po})["message"]
    for k in ("price_list_rate", "base_price_list_rate", "rate_with_margin", "base_rate_with_margin", "rate", "base_rate", "net_rate",
              "base_net_rate", "stock_uom_rate", "valuation_rate", "amount", "base_amount", "net_amount", "base_net_amount"):
        d["items"][0].pop(k, None)  # stale PO price fields; the server recalculates from the spread rate
    d["items"][0].update({"qty": 110, "received_qty": 110, "rate": 7.2727, "custom_paid_qty": 100, "custom_bonus_qty": 10, "custom_bill_rate": 8,
        "price_list_rate": 7.2727, "rate_with_margin": 7.2727, "margin_rate_or_amount": 0, "discount_percentage": 0,
        "use_serial_batch_fields": 1, "batch_no": "TEST-B-1", "custom_batch_code": "B-1", "custom_expiry_date": "2027-06-30"})
    d.update({"remarks": "TEST-scenario-S", "taxes_and_charges": "Nepal Tax - TP", "apply_discount_on": "Net Total", "discount_amount": 100,
              "taxes": [{"charge_type": "On Net Total", "account_head": "VAT - TP", "description": "VAT 13%", "rate": 13, "add_deduct_tax": "Add", "category": "Total"}]})
    r = erp.create("Purchase Receipt", d)
    assert "data" in r, r
    assert (round(r["data"]["net_total"], 2), round(r["data"]["grand_total"], 2)) == (700.0, 791.0), ("draft totals wrong, not submitting", r["data"]["net_total"], r["data"]["grand_total"])
    s = erp.submit("Purchase Receipt", r["data"]["name"])
    assert "_error" not in s, s
    return r["data"]["name"]


def test_bonus_over_order_allowed():
    name = scenario_s_receipt()
    d = erp.doc("Purchase Receipt", name)["data"]
    check("receipt of 110 against an order of 100 (bonus) submits", d["docstatus"] == 1 and d["items"][0]["qty"] == 110, name)


def test_discount_copies_to_invoice():
    name = scenario_s_receipt()
    pr = erp.doc("Purchase Receipt", name)["data"]
    check("receipt totals: discount 100, net 700, VAT 91, grand 791",
          (pr["discount_amount"], round(pr["net_total"], 2), round(pr["total_taxes_and_charges"], 2), round(pr["grand_total"], 2)) == (100, 700.0, 91.0, 791.0),
          str((pr["discount_amount"], pr["net_total"], pr["total_taxes_and_charges"], pr["grand_total"])))
    inv = erp.doc("Purchase Invoice", scenario_s_invoice())["data"]
    check("invoice made from the receipt carries the Rs100 discount", inv.get("discount_amount") == 100, f"discount_amount={inv.get('discount_amount')}")
    row = inv["items"][0]
    got = (row.get("custom_paid_qty"), row.get("custom_bonus_qty"), row.get("custom_bill_rate"))
    check("invoice row carries paid 100, bonus 10, bill rate 8", got == (100, 10, 8), str(got))


def scenario_s_invoice():
    """Invoice made from the scenario S receipt, approved by test-accounts. Built once, then reused."""
    ex = erp.get("Purchase Invoice", fields=["name"], filters=[["remarks", "=", "TEST-scenario-S"], ["docstatus", "=", 1]])["data"]
    if ex:
        return ex[0]["name"]
    rec = scenario_s_receipt()
    with as_user("test-accounts@example.com"):
        inv = erp.call("POST", "/api/method/erpnext.stock.doctype.purchase_receipt.purchase_receipt.make_purchase_invoice", {"source_name": rec})["message"]
        inv.update({"remarks": "TEST-scenario-S", "bill_no": "TEST-INV-8841", "bill_date": "2026-12-01"})
        r = erp.create("Purchase Invoice", inv)
        assert "data" in r, r
        name = r["data"]["name"]
        assert (round(r["data"]["net_total"], 2), round(r["data"]["grand_total"], 2)) == (700.0, 791.0), ("invoice totals wrong", r["data"]["net_total"], r["data"]["grand_total"])
        for action in ("Send for Approval", "Approve"):
            x = _act("Purchase Invoice", name, action)
            assert "_error" not in x, (action, x)
    return name


def test_update_stock_hidden():
    f = next(x for x in meta("Purchase Invoice")["fields"] if x["fieldname"] == "update_stock")
    check("Update Stock is hidden and off by default", f.get("hidden") == 1 and str(f.get("default")) in ("0", "None", ""), f"hidden={f.get('hidden')} default={f.get('default')}")


def test_no_double_stock():
    rec = scenario_s_receipt()
    inv = scenario_s_invoice()
    d = erp.doc("Purchase Invoice", inv)["data"]
    check("invoice from receipt is approved, Update Stock off", d["docstatus"] == 1 and d["update_stock"] == 0 and d.get("workflow_state") == "Approved", f"{inv} {d['docstatus']} {d['update_stock']}")
    n_inv = erp.get("Stock Ledger Entry", fields=["name"], filters=[["voucher_type", "=", "Purchase Invoice"], ["voucher_no", "=", inv]])["data"]
    n_rec = erp.get("Stock Ledger Entry", fields=["actual_qty"], filters=[["voucher_type", "=", "Purchase Receipt"], ["voucher_no", "=", rec], ["is_cancelled", "=", 0]])["data"]
    check("stock goes up once: 0 entries from the invoice, 1 (+110) from the receipt", len(n_inv) == 0 and [x["actual_qty"] for x in n_rec] == [110.0], f"inv={len(n_inv)} rec={n_rec}")


import time


def _batch(item, code, expiry):
    name = f"{item}-{code}"
    if not erp.doc("Batch", name).get("data"):
        r = erp.create("Batch", {"batch_id": name, "item": item, "expiry_date": expiry})
        assert "_error" not in r, r
    return name


def _small_receipt(remarks, rows):
    """rows: (item, batch_code, expiry, expiry_return, months). Submitted receipt, no PO, 10 units at Rs8 each."""
    items = []
    for item, code, expiry, ret, months in rows:
        b = _batch(item, code, expiry)
        items.append({"item_code": item, "qty": 10, "received_qty": 10, "rate": 8, "warehouse": "Stores - TP", "use_serial_batch_fields": 1, "batch_no": b,
                      "custom_batch_code": code, "custom_expiry_date": expiry, "custom_paid_qty": 10, "custom_bonus_qty": 0, "custom_bill_rate": 8,
                      "custom_expiry_return": ret, "custom_return_months": months})
    r = erp.create("Purchase Receipt", {"supplier": "TEST-Supplier", "company": "Test Pharmacy", "remarks": remarks, "items": items})
    assert "data" in r, r
    s = erp.submit("Purchase Receipt", r["data"]["name"])
    assert "_error" not in s, s
    return r["data"]["name"]


def test_receipt_reminder():
    if not erp.get("Notification", filters=[["name", "=", "TEST-Goods received, bill pending"], ["enabled", "=", 1]]).get("data"):
        check("receipt submit reminds accounts", False, "notification not set up yet (not creating a test receipt)")
        return
    ex = erp.get("Purchase Receipt", fields=["name"], filters=[["remarks", "=", "TEST-reminder"], ["docstatus", "=", 1]])["data"]
    name = ex[0]["name"] if ex else _small_receipt("TEST-reminder", [("TEST-ITEM-B", "REM-1", "2028-06-30", 0, 3)])
    logs = []
    for _ in range(10):
        logs = erp.get("Notification Log", fields=["name", "for_user"], filters=[["document_type", "=", "Purchase Receipt"], ["document_name", "=", name]])["data"]
        if logs:
            break
        time.sleep(2)
    check("receipt submit puts a reminder in the accounts user's bell", any(x["for_user"] == "test-accounts@example.com" for x in logs), f"{name} {logs}")


def _due_batches():
    r = erp.call("GET", "/api/method/frappe.desk.query_report.run", params={"report_name": "TEST-Expiry Return Due", "filters": {}})
    if "_error" in r:
        return None
    return {row[4] if isinstance(row, list) else row.get("batch") for row in r["message"]["result"]}


def test_expiry_return_report():
    due = _due_batches()
    if due is None:
        check("expiry return report lists due batches only", False, "report not set up yet (not creating a test receipt)")
        return
    ex = erp.get("Purchase Receipt", fields=["name"], filters=[["remarks", "=", "TEST-expiry-return"], ["docstatus", "=", 1]])["data"]
    if not ex:
        _small_receipt("TEST-expiry-return", [("TEST-ITEM-A", "ER-SOON", "2027-01-31", 1, 3), ("TEST-ITEM-B", "ER-FAR", "2028-01-07", 1, 3), ("TEST-ITEM-A", "ER-NO", "2027-01-31", 0, 3)])
        due = _due_batches()
    check("expiry return: due batch listed, far batch and 'No' batch not listed",
          "TEST-ITEM-A-ER-SOON" in due and "TEST-ITEM-B-ER-FAR" not in due and "TEST-ITEM-A-ER-NO" not in due, str(sorted(due)))


def test_expiry_default_alert():
    n = erp.get("Notification", fields=["name", "event", "days_in_advance", "date_changed", "document_type"],
                filters=[["name", "=", "TEST-Expiry return due (90 days)"]])["data"]
    check("daily 90-day expiry alert exists on Batch", bool(n) and n[0]["document_type"] == "Batch" and n[0]["days_in_advance"] == 90 and n[0]["date_changed"] == "expiry_date", str(n))


MODES = {"Cash": "Cash - TP", "Cheque": "TEST-Bank - TP", "Bank Transfer": "TEST-Bank - TP", "Mobile Banking": "TEST-Bank - TP", "E-wallet": "TEST-Wallet - TP"}


def test_payment_modes():
    for mode, acct in MODES.items():
        d = erp.doc("Mode of Payment", mode).get("data")
        got = [(a["company"], a["default_account"]) for a in (d or {}).get("accounts", [])]
        check(f"payment mode {mode} -> {acct}", ("Test Pharmacy", acct) in got, str(got))


def _stock_qty(item):
    return sum(b["actual_qty"] for b in erp.get("Bin", fields=["actual_qty"], filters=[["item_code", "=", item]])["data"])


def _receipt_from_po(po, paid, bonus, bill, code, expiry, expect_net, expect_vat):
    d = erp.call("POST", "/api/method/erpnext.buying.doctype.purchase_order.purchase_order.make_purchase_receipt", {"source_name": po})["message"]
    it = d["items"][0]
    for k in ("price_list_rate", "base_price_list_rate", "rate_with_margin", "base_rate_with_margin", "rate", "base_rate", "net_rate", "base_net_rate",
              "stock_uom_rate", "valuation_rate", "amount", "base_amount", "net_amount", "base_net_amount"):
        it.pop(k, None)
    qty = paid + bonus
    spread = round(paid * bill / qty, 4)
    batch = _batch(it["item_code"], code, expiry)
    it.update({"qty": qty, "received_qty": qty, "rate": spread, "price_list_rate": spread, "rate_with_margin": spread, "margin_rate_or_amount": 0, "discount_percentage": 0,
               "custom_paid_qty": paid, "custom_bonus_qty": bonus, "custom_bill_rate": bill, "use_serial_batch_fields": 1, "batch_no": batch,
               "custom_batch_code": code, "custom_expiry_date": expiry})
    d["remarks"] = "TEST-chain-2"
    r = erp.create("Purchase Receipt", d)
    assert "data" in r, r
    got = (round(r["data"]["net_total"], 2), round(r["data"]["total_taxes_and_charges"], 2))
    assert got == (expect_net, expect_vat), ("draft receipt totals wrong, not submitting", got)
    s = erp.submit("Purchase Receipt", r["data"]["name"])
    assert "_error" not in s, s
    return r["data"]["name"]


def _invoice_from_receipt(rec, bill_no):
    with as_user("test-accounts@example.com"):
        inv = erp.call("POST", "/api/method/erpnext.stock.doctype.purchase_receipt.purchase_receipt.make_purchase_invoice", {"source_name": rec})["message"]
        inv.update({"remarks": "TEST-chain-2", "bill_no": bill_no, "bill_date": "2026-12-01"})
        r = erp.create("Purchase Invoice", inv)
        assert "data" in r, r
        name = r["data"]["name"]
        for action in ("Send for Approval", "Approve"):
            x = _act("Purchase Invoice", name, action)
            assert "_error" not in x, (action, x)
    return name


def _pay(invoice):
    pe = erp.call("GET", "/api/method/erpnext.accounts.doctype.payment_entry.payment_entry.get_payment_entry", params={"dt": "Purchase Invoice", "dn": invoice})["message"]
    pe.update({"mode_of_payment": "Bank Transfer", "paid_from": "TEST-Bank - TP", "reference_no": "TEST-TRF-1", "reference_date": "2026-12-02", "remarks": "TEST-chain-2"})
    r = erp.create("Payment Entry", pe)
    assert "data" in r, r
    s = erp.submit("Payment Entry", r["data"]["name"])
    assert "_error" not in s, s
    return r["data"]["name"]


def test_end_to_end():
    po = "PUR-ORD-2026-00002"
    ex = erp.get("Purchase Receipt", fields=["name"], filters=[["remarks", "=", "TEST-chain-2"], ["docstatus", "=", 1]], order_by="creation")["data"]
    if not ex:
        before = _stock_qty("TEST-PARA-500")
        r1 = _receipt_from_po(po, 60, 6, 5, "P1", "2027-09-30", 300.0, 39.0)
        r2 = _receipt_from_po(po, 40, 4, 5, "P2", "2027-10-31", 200.0, 26.0)
        i1 = _invoice_from_receipt(r1, "TEST-INV-9001")
        i2 = _invoice_from_receipt(r2, "TEST-INV-9002")
        _pay(i1)
        check("stock of TEST-PARA-500 went up by 110 (paid 100 + bonus 10)", _stock_qty("TEST-PARA-500") - before == 110, f"{before} -> {_stock_qty('TEST-PARA-500')}")
    invs = erp.get("Purchase Invoice", fields=["name", "grand_total", "total_taxes_and_charges", "outstanding_amount", "status", "update_stock", "workflow_state"],
                   filters=[["remarks", "=", "TEST-chain-2"], ["docstatus", "=", 1]], order_by="creation")["data"]
    check("two approved invoices, VAT 13% on each (39 and 26), Update Stock off",
          [(round(x["total_taxes_and_charges"], 2), x["update_stock"], x["workflow_state"]) for x in invs] == [(39.0, 0, "Approved"), (26.0, 0, "Approved")], str(invs))
    check("invoice 1 paid in full by Bank Transfer, invoice 2 unpaid or paid by hand in the browser", [round(x["outstanding_amount"], 2) for x in invs] in ([0.0, 226.0], [0.0, 0.0]), str([x["outstanding_amount"] for x in invs]))
    p = erp.doc("Purchase Order", po)["data"]
    check("PO 2 is Completed (100% received and billed)", p["status"] == "Completed", f"{p['status']} recv={p['per_received']} bill={p['per_billed']}")
    for x in invs:
        gl = erp.get("GL Entry", fields=["debit", "credit"], filters=[["voucher_no", "=", x["name"]], ["is_cancelled", "=", 0]])["data"]
        d, c = round(sum(g["debit"] for g in gl), 2), round(sum(g["credit"] for g in gl), 2)
        check(f"ledger balances for {x['name']} (debit = credit)", d == c and d > 0, f"{d} vs {c}")
    pe = erp.get("Payment Entry", fields=["name", "mode_of_payment", "paid_amount"], filters=[["reference_no", "=", "TEST-TRF-1"], ["docstatus", "=", 1]])["data"]
    check("one payment entry of 339 by Bank Transfer", [(x["mode_of_payment"], round(x["paid_amount"], 2)) for x in pe] == [("Bank Transfer", 339.0)], str(pe))
    docs = _mismatch_docs()
    names = {x["name"] for x in invs} | {x["name"] for x in erp.get("Purchase Receipt", fields=["name"], filters=[["remarks", "=", "TEST-chain-2"]])["data"]}
    check("no line of this run is in the Bonus Mismatch report", docs is not None and not (docs & names), str(docs & names if docs else docs))


def test_supplier_dda_fills():
    erp.update("Supplier", "TEST-Supplier", {"custom_dda_no": "TEST-DDA-4521"})
    name = _new_po("TEST-verify-draft")
    d = erp.doc("Purchase Order", name)["data"]
    check("supplier DDA no. fills in on a new PO by itself", d.get("custom_supplier_dda_no") == "TEST-DDA-4521", str(d.get("custom_supplier_dda_no")))
    erp.call("DELETE", "/api/resource/Purchase%20Order/" + urllib.parse.quote(name))  # scratch draft made by this test


def test_submitted_cannot_be_deleted():
    r = erp.call("DELETE", "/api/resource/Purchase%20Receipt/MAT-PRE-2026-00009")
    check("a submitted receipt cannot be deleted", "_error" in r, str(r.get("msg", ""))[:90])
    r = erp.call("DELETE", "/api/resource/Purchase%20Invoice/ACC-PINV-2026-00006")
    check("a submitted invoice cannot be deleted", "_error" in r, str(r.get("msg", ""))[:90])


def _main():
    erp.login()
    test_undo_works()
    test_batch_typed_new_rejected()
    test_batch_precreated_receipt()
    test_same_batch_two_items_refused()
    test_fields_exist()
    test_receipt_grid()
    test_item_groups_and_generic_rule()
    test_invoice_list_shows_payment_status()
    test_manufacturer_all_makers_dropdown()
    test_item_has_visible_manufacturer()
    test_line_takes_item_manufacturer()
    test_manufacturer_follows_the_chain()
    test_item_code_is_automatic()
    test_item_links_show_product_name()
    test_item_search_finds_generic_name()
    test_order_grid()
    test_invoice_grid_shows_bill_rate()
    test_bonus_scenario_S()
    test_bonus_zero()
    test_bonus_mismatch_detected()
    test_one_active_workflow_each()
    test_receipt_required()
    test_item_product_name_rules()
    test_item_swap_and_undo()
    test_submit_only_for_approvers()
    test_approver_moves_po()
    test_bonus_over_order_allowed()
    test_discount_copies_to_invoice()
    test_update_stock_hidden()
    test_no_double_stock()
    test_receipt_reminder()
    test_expiry_return_report()
    test_expiry_default_alert()
    test_payment_modes()
    test_end_to_end()
    test_supplier_dda_fills()
    test_submitted_cannot_be_deleted()
    print(f"{sum(RESULTS)}/{len(RESULTS)} passed")
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == "__main__":
    with runlock.hold("verify_purchasing"):
        _main()
