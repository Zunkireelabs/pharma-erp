import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp, apply_pos_patch as pp, runlock

RESULTS = []


def _sample_path(name):
    """Sample PDFs of the printed bill carry the shop's real details: they go to the git-ignored temp-ss/ folder, never into a tracked folder."""
    d = os.path.join(ROOT, "temp-ss")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, name)


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    return ok


# ---------- Task 1: POS patch ----------
def test_patch_marker_served():
    try:
        ok = pp.MARKER in pp.served_text()
    except Exception as e:
        ok = False
        pp.LAST_MESSAGE = str(e)
    check("patched POS file is served (marker present)", ok, "" if ok else "run: python3 -I scripts/apply_pos_patch.py")


def test_patch_mounted_both_containers():
    check("patch mounted in backend and frontend containers", pp.is_applied(), pp.LAST_MESSAGE)


def test_patch_missing_fails():
    ok = pp.is_applied(compose_files=[pp.PWD]) is False
    check("plain pwd.yml reports patch missing and names the override file", ok and "pos-patch.override.yml" in pp.LAST_MESSAGE, pp.LAST_MESSAGE[:90])
    ok2 = pp.is_applied(compose_files=[pp.PWD, pp.OVERRIDE]) is True
    check("pwd.yml + override file carries the patch", ok2, pp.LAST_MESSAGE[:90])


def test_patch_survives_recreate():
    # Recreates the backend and frontend containers (data is kept). Only with RECREATE_TEST=1.
    if os.environ.get("RECREATE_TEST") != "1":
        print("SKIP patch survives recreate (set RECREATE_TEST=1; it restarts 2 containers, data kept)")
        return
    import subprocess
    subprocess.run(["docker", "compose", "--env-file", pp.ENVFILE, "-p", pp.PROJECT, "-f", pp.PWD, "-f", pp.OVERRIDE, "up", "-d", "--force-recreate", "--no-deps", "backend", "frontend"], capture_output=True)
    ok = False
    for _ in range(40):
        time.sleep(3)
        try:
            ok = pp.is_applied()
            if ok:
                break
        except Exception:
            pass
    check("patch still served after containers are recreated", ok, pp.LAST_MESSAGE)
    wait_for_erp()
    erp.login()


def test_patch_text_is_small_and_built_from_original():
    o = open(pp.ORIGINAL, encoding="utf-8").read()
    p = open(pp.PATCHED, encoding="utf-8").read()
    ok = p.startswith(pp.MARKER + "\n") and "zk_remark_box" in p and 0 < len(p) - len(o) < 3000
    check("patched file = original + marker + remark box only", ok, f"+{len(p) - len(o)} bytes")


def test_remark_saved_on_pos_invoice():
    # ERPNext v16.61 stores POS sales as Sales Invoice (is_pos=1). Created by the browser check: a POS sale where staff typed a remark starting TEST-remark
    wait_for_erp()
    erp.login()
    rows = erp.get("Sales Invoice", fields=["name", "remarks"], filters=[["is_pos", "=", 1], ["remarks", "like", "TEST-remark%"], ["docstatus", "=", 1]], limit_page_length=5)["data"]
    check("POS sale made with the patched screen kept the typed remark", len(rows) > 0, str(rows[:1]))


def test_pos_unpaid_sale_saved():
    # Browser spike (agent-browser): TEST-Credit Co, 2 x TEST-PARA-500, paid 0, remark "TEST-remark credit", Complete Order
    erp.login()
    rows = erp.get("Sales Invoice", fields=["name", "status", "outstanding_amount", "remarks", "customer"],
                   filters=[["is_pos", "=", 1], ["remarks", "=", "TEST-remark credit"], ["docstatus", "=", 1]])["data"]
    ok = bool(rows) and rows[0]["status"] in ("Unpaid", "Overdue") and rows[0]["outstanding_amount"] == 7  # ERPNext turns Unpaid into Overdue once the due date has passed (the sale is from an earlier day) and rows[0]["customer"] == "TEST-Credit Co"
    check("POS sale with nothing paid is saved as Unpaid (outstanding 7) with its remark", ok, str(rows[:1]))


# ---------- Task 2: VAT inside MRP, selling prices ----------
def draft_pos_sale(rate, qty=1, item="TEST-PARA-500", customer="TEST-Customer", paid=None):
    """Makes a throw-away POS draft (never submitted, no stock effect) and returns the saved document. Caller deletes it."""
    body = {"customer": customer, "company": "Test Pharmacy", "is_pos": 1, "pos_profile": "TEST-Counter-1", "update_stock": 1,
            "set_warehouse": "Stores - TP", "taxes_and_charges": "Nepal Tax - TP", "remarks": "TEST-verify-scratch",
            "items": [{"item_code": item, "qty": qty, "rate": rate, "warehouse": "Stores - TP"}],
            "payments": [{"mode_of_payment": "Cash", "amount": paid if paid is not None else rate * qty}]}
    r = erp.create("Sales Invoice", body)
    return r


def drop(name):
    erp.call("DELETE", "/api/resource/Sales%20Invoice/" + name)


def test_vat_inside_s1():
    erp.login()
    r = draft_pos_sale(100)
    if "_error" in r:
        check("S1 draft could be made", False, str(r.get("msg", ""))[:120]); return
    d = r["data"]
    try:
        got = (d["net_total"], d["total_taxes_and_charges"], d["grand_total"], d["rounded_total"], d["rounding_adjustment"])
        check("S1: MRP 100 -> net 88.50, VAT 11.50, grand 100.00, rounded 100, rounding 0", got == (88.5, 11.5, 100.0, 100.0, 0.0), str(got))
    finally:
        drop(d["name"])


import setup_selling as ss


def test_latest_mrp_rule_pure():
    rows = [
        {"item_code": "X", "batch_no": "X-1", "custom_mrp_piece": 4, "posting_date": "2026-12-01", "posting_time": "9:00:00", "creation": "a"},
        {"item_code": "X", "batch_no": "X-2", "custom_mrp_piece": 5, "posting_date": "2026-12-01", "posting_time": "10:30:0.5", "creation": "b"},
        {"item_code": "X", "batch_no": "X-3", "custom_mrp_piece": 0, "posting_date": "2026-12-05", "posting_time": "9:00:00", "creation": "c"},
        {"item_code": "Y", "batch_no": "Y-1", "custom_mrp_piece": 0, "posting_date": "2026-12-01", "posting_time": "9:00:00", "creation": "d"},
    ]
    best = ss.latest_mrp_prices(rows)
    check("rule: newest receipt WITH an MRP wins (9:00 < 10:30; a later row with MRP 0 is ignored; no MRP -> no price)",
          best["X"]["custom_mrp_piece"] == 5 and "Y" not in best, str({k: v["custom_mrp_piece"] for k, v in best.items()}))


def _mrp_receipt(remarks, item, code, mrp, posting_date=None):
    """Submitted receipt, 10 units at Rs2, MRP per piece `mrp`. Test data, kept (submitted documents cannot be deleted)."""
    ex = erp.get("Purchase Receipt", fields=["name"], filters=[["remarks", "=", remarks], ["docstatus", "=", 1]])["data"]
    if ex:
        return ex[0]["name"]
    b = f"{item}-{code}"
    if not erp.doc("Batch", b).get("data"):
        assert "_error" not in erp.create("Batch", {"batch_id": b, "item": item, "expiry_date": "2028-12-31"})
    back = {"set_posting_time": 1, "posting_date": posting_date, "posting_time": "10:00:00"} if posting_date else {}
    r = erp.create("Purchase Receipt", {**back, "supplier": "TEST-Supplier", "company": "Test Pharmacy", "remarks": remarks, "items": [{
        "item_code": item, "qty": 10, "received_qty": 10, "rate": 2, "warehouse": "Stores - TP", "use_serial_batch_fields": 1, "batch_no": b,
        "custom_batch_code": code, "custom_expiry_date": "2028-12-31", "custom_paid_qty": 10, "custom_bonus_qty": 0, "custom_bill_rate": 2,
        "custom_mrp_strip": mrp, "custom_mrp_piece": mrp}]})
    assert "data" in r, r
    s = erp.submit("Purchase Receipt", r["data"]["name"])
    assert "_error" not in s, s
    return r["data"]["name"]


def mrp_fixtures():
    for item in ("TEST-MRP-UP", "TEST-MRP-DOWN", "TEST-MRP-HAND", "TEST-MRP-OLD", "TEST-MRP-ZERO"):
        if not erp.doc("Item", item).get("data"):
            r = erp.create("Item", {"item_code": item, "item_name": item + " 10 mg", "item_group": "Medicine", "stock_uom": "Nos", "is_stock_item": 1, "has_batch_no": 1})
            assert "_error" not in r, r
    _mrp_receipt("TEST-mrp-up-1", "TEST-MRP-UP", "B1", 4)
    time.sleep(1.2)
    _mrp_receipt("TEST-mrp-up-2", "TEST-MRP-UP", "B2", 5)
    _mrp_receipt("TEST-mrp-down-1", "TEST-MRP-DOWN", "B1", 7)
    time.sleep(1.2)
    _mrp_receipt("TEST-mrp-down-2", "TEST-MRP-DOWN", "B2", 5)
    _mrp_receipt("TEST-mrp-hand-1", "TEST-MRP-HAND", "B1", 5)
    _mrp_receipt("TEST-mrp-old-1", "TEST-MRP-OLD", "B1", 9)                                  # received today, MRP 9
    _mrp_receipt("TEST-mrp-old-2", "TEST-MRP-OLD", "B2", 6, posting_date="2026-11-01")      # made later but dated earlier, MRP 6
    _mrp_receipt("TEST-mrp-zero-1", "TEST-MRP-ZERO", "B1", 0)                                # MRP not typed


def _prices(items):
    return erp.get("Item Price", fields=["name", "item_code", "price_list_rate"], filters=[["item_code", "in", items], ["price_list", "=", "Standard Selling"]])["data"]


def test_price_from_latest_receipt():
    erp.login()
    mrp_fixtures()
    for p in _prices(["TEST-MRP-UP", "TEST-MRP-DOWN"]):  # start from "no price yet" (our own earlier test prices)
        erp.call("DELETE", "/api/resource/Item%20Price/" + p["name"])
        ss.manifest_forget("Item Price", p["name"])
    done = ss.setup_selling_prices()
    got = _prices(["TEST-MRP-UP", "TEST-MRP-DOWN"])
    # TEST-MRP-UP also has browser-made receipts MAT-PRE-2026-00031..34 (see ledger); its newest by date is -00033 with MRP 8.
    want = {"TEST-MRP-UP": 8, "TEST-MRP-DOWN": 5}
    check("an item with no price gets the MRP of its newest received receipt (UP: 4, 5, ... newest 8; DOWN: 7 then 5 -> 5)",
          len(got) == 2 and all(x["price_list_rate"] == want[x["item_code"]] for x in got) and set(done) >= {"TEST-MRP-UP", "TEST-MRP-DOWN"}, str(got))
    again = ss.setup_selling_prices()
    check("setup_selling_prices is re-runnable: second run creates nothing, no duplicates", "TEST-MRP-UP" not in again and len(_prices(["TEST-MRP-UP", "TEST-MRP-DOWN"])) == 2, str(again))
    check("an item with no MRP gets no price (TEST-ITEM-A keeps none in Standard Selling)", not _prices(["TEST-ITEM-A"]))
    m = ss._load()["created"]
    check("created prices are logged in the manifest", all(["Item Price", p["name"]] in m for p in got))


def _set_price(item, rate):
    """A price set 'by hand' (not made by setup_selling_prices, so undo must restore its old value, not delete it)."""
    ex = _prices([item])
    if ex:
        erp.update("Item Price", ex[0]["name"], {"price_list_rate": rate})
    else:
        r = erp.create("Item Price", {"item_code": item, "price_list": "Standard Selling", "price_list_rate": rate, "selling": 1, "currency": "NPR"})
        assert "_error" not in r, r


def test_hand_set_price_replaced_by_newer_mrp():
    """(user's decision after Task 2: the selling price FOLLOWS the newest receipt MRP; this replaces 'never overwrite')"""
    erp.login()
    mrp_fixtures()
    _set_price("TEST-MRP-HAND", 3)
    for e in [e for e in ss._load()["created"] if e[0] == "Item Price" and e[1] == _prices(["TEST-MRP-HAND"])[0]["name"]]:
        ss.manifest_forget(*e)  # older runs listed it as created; a hand-set price must be restored, not deleted
    done = ss.setup_selling_prices()
    got = _prices(["TEST-MRP-HAND"])
    old = [e for e in ss._load()["restore"] if e[0] == "Item Price" and got and e[1] == got[0]["name"]]
    check("a hand-set price 3 IS replaced by the newest receipt MRP 5; the old value is kept in the manifest for undo",
          len(got) == 1 and got[0]["price_list_rate"] == 5 and done.get("TEST-MRP-HAND") == 5 and len(old) == 1 and old[0][3] == 3, str(got) + str(old))
    check("a second run changes nothing", ss.setup_selling_prices() == {} and _prices(["TEST-MRP-HAND"])[0]["price_list_rate"] == 5)


def test_older_dated_receipt_does_not_change_price():
    erp.login()
    mrp_fixtures()
    _set_price("TEST-MRP-OLD", 1)
    ss.setup_selling_prices()
    got = _prices(["TEST-MRP-OLD"])
    check("a receipt dated EARLIER (made later, MRP 6) does not change the price: it follows the receipt dated latest (MRP 9)", got and got[0]["price_list_rate"] == 9, str(got))


def test_zero_mrp_changes_nothing():
    erp.login()
    mrp_fixtures()
    _set_price("TEST-MRP-ZERO", 4)
    done = ss.setup_selling_prices()
    got = _prices(["TEST-MRP-ZERO"])
    check("a receipt with MRP 0 changes nothing (price stays 4)", got and got[0]["price_list_rate"] == 4 and "TEST-MRP-ZERO" not in done, str(got))


PRICE_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "price_rule.js")


def test_price_rule_logic_node():
    if not os.path.exists(PRICE_JS):
        check("price rule logic (Node)", False, "scripts/price_rule.js missing"); return
    prog = open(PRICE_JS).read() + """
const out = [zkTs("2026-12-03", "0:08:0.7"), zkTs("2026-12-03", "22:32:28.07608"),
  zkIsNewest("2026-12-03 10:00:00.000000", ["2026-12-03 09:59:59.000000", "2026-11-01 10:00:00.000000"]),
  zkIsNewest("2026-11-01 10:00:00.000000", ["2026-12-03 09:59:59.000000"]),
  zkIsNewest("2026-12-03 10:00:00.000000", []), zkIsNewest("2026-12-03 10:00:00.000000", ["2026-12-03 10:00:00.000000"]),
  zkPriceFor(false, 5), zkPriceFor(true, 5), zkPriceFor(false, 0), zkPriceFor(false, "")];
console.log(JSON.stringify(out));"""
    r = subprocess.run(["node", "-e", prog], capture_output=True, text=True)
    want = ["2026-12-03 00:08:00.700000", "2026-12-03 22:32:28.076080", True, False, True, True, 5, 0, 0, 0]
    got = json.loads(r.stdout) if r.returncode == 0 else r.stderr[-150:]
    check("price rule (time stamp, newest receipt, no price for returns or MRP 0), tested with Node", got == want, str(got))


def test_price_client_script_and_roles():
    erp.login()
    cs = erp.doc("Client Script", ss.PRICE_CS_NAME).get("data") or {}
    rule = open(PRICE_JS).read().strip() if os.path.exists(PRICE_JS) else "<missing>"
    check("Client Script on Purchase Receipt (price follows newest MRP on submit) is installed and holds the tested rule",
          cs.get("dt") == "Purchase Receipt" and bool(cs.get("enabled")) and rule in (cs.get("script") or ""), str(bool(cs)))
    perms = ss._perms("Item Price")
    want = {r: perms.get((r, 0), {}) for r in ("Stock User", "Purchase User", "Stock Manager")}
    ok = all(x.get("read") and x.get("write") and x.get("create") for x in want.values()) and not perms.get(("Accounts User", 0), {}).get("write")
    check("only the roles that submit receipts (Stock User, Purchase User, Stock Manager) may write Item Price besides the Master Managers", ok, str({k: (x.get("write"), x.get("create")) for k, x in want.items()}))
    # real users: test-staff (Stock User) can write a Standard Selling price; a user with only Sales User cannot (test-salesonly)
    n = _prices(["TEST-MRP-HAND"])[0]["name"]
    _set_price("TEST-MRP-HAND", 5)
    with as_user("test-staff@example.com"):
        erp.update("Item Price", n, {"price_list_rate": 6})
    now1 = _prices(["TEST-MRP-HAND"])[0]["price_list_rate"]
    _set_price("TEST-MRP-HAND", 5)
    with as_user(ss.SALES_ONLY):
        r2 = erp.update("Item Price", n, {"price_list_rate": 7})
    now2 = _prices(["TEST-MRP-HAND"])[0]["price_list_rate"]
    _set_price("TEST-MRP-HAND", 5)
    check("a Stock User can write a Standard Selling price; a user with only Sales User cannot", now1 == 6 and now2 == 5, f"stock user -> {now1}, sales-only user -> {now2} {str(r2.get('msg', ''))[:50]}")


def test_older_batch_higher_mrp_warns():
    erp.login()
    mrp_fixtures()
    w = ss.mrp_warnings()
    mine = [x for x in w if x[0] in ("TEST-MRP-UP", "TEST-MRP-DOWN")]
    check("warning lists the older batch with the higher MRP still in stock, and only that one",
          len(mine) == 1 and mine[0][:4] == ("TEST-MRP-DOWN", "TEST-MRP-DOWN-B1", 7, 5) and mine[0][4] == 10, str(mine))


def test_vat_undo_restores():
    import json, subprocess, tempfile
    erp.login()
    t = erp.doc("Sales Taxes and Charges Template", ss.TAX_TEMPLATE)["data"]
    old = [{**r, "included_in_print_rate": 0} for r in t["taxes"]]
    tmp = os.path.join(tempfile.mkdtemp(), "m.json")
    json.dump({"created": [], "restore": [["Sales Taxes and Charges Template", ss.TAX_TEMPLATE, "taxes", old]]}, open(tmp, "w"))
    subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "undo_selling.py")], check=True, capture_output=True, env={**os.environ, "SELLING_MANIFEST": tmp})
    off = erp.doc("Sales Taxes and Charges Template", ss.TAX_TEMPLATE)["data"]["taxes"][0]["included_in_print_rate"]
    ss.setup_vat_inside()
    on = erp.doc("Sales Taxes and Charges Template", ss.TAX_TEMPLATE)["data"]["taxes"][0]["included_in_print_rate"]
    check("undo restores 'VAT added on top'; setup puts 'VAT inside price' back", off == 0 and on == 1, f"after undo {off}, after setup {on}")


def test_sale_at_item_price_total_equals_mrp():
    erp.login()
    for qty, want in ((1, 3.0), (7, 21.0)):
        r = erp.create("Sales Invoice", {"customer": "TEST-Customer", "company": "Test Pharmacy", "is_pos": 1, "pos_profile": "TEST-Counter-1", "update_stock": 1,
                       "set_warehouse": "Stores - TP", "taxes_and_charges": "Nepal Tax - TP", "remarks": "TEST-verify-scratch",
                       "items": [{"item_code": "TEST-PARA-500", "qty": qty, "warehouse": "Stores - TP"}], "payments": [{"mode_of_payment": "Cash", "amount": want}]})
        if "_error" in r:
            check(f"price-list sale x{qty} could be made", False, str(r.get("msg", ""))[:120]); continue
        d = r["data"]
        try:
            ok = d["grand_total"] == want and d["rounded_total"] == want and d["rounding_adjustment"] == 0 and round(d["net_total"] + d["total_taxes_and_charges"], 2) == want
            check(f"sale x{qty} at the price-list rate: grand total = MRP x qty ({want}), rounding 0, net + VAT = total", ok,
                  f"net {d['net_total']} vat {d['total_taxes_and_charges']} grand {d['grand_total']} rounded {d['rounded_total']} adj {d['rounding_adjustment']}")
        finally:
            drop(d["name"])


# ---------- Task 3: customers and Walk-in ----------
def customer_meta():
    m = erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": "Customer"})
    return {x["fieldname"]: x for x in m["docs"][0]["fields"]}


def test_customer_company_fields():
    f = customer_meta()
    want = 'eval:doc.customer_type=="Company"'
    ok = all(n in f and f[n]["fieldtype"] == "Data" and f[n].get("depends_on") == want for n in ("custom_contact_person", "custom_pan_vat"))
    check("Customer has Contact person and PAN/VAT, shown for Company customers only", ok, str({n: (f.get(n) or {}).get("depends_on") for n in ("custom_contact_person", "custom_pan_vat")}))
    check("Customer kind is ERPNext's own Individual/Company choice", set(f["customer_type"]["options"].split("\n")) >= {"Company", "Individual"})


def test_company_fields_in_pos_quick_entry():
    f = customer_meta()
    ok = all(f.get(n, {}).get("allow_in_quick_entry") == 1 for n in ("custom_contact_person", "custom_pan_vat"))
    check("Contact person and PAN/VAT are offered in the quick 'New Customer' pop-up the POS opens", ok, str({n: f.get(n, {}).get("allow_in_quick_entry") for n in ("custom_contact_person", "custom_pan_vat")}))


def test_company_customer_saves_details():
    erp.login()
    n = "TEST-Fields Co"
    erp.call("DELETE", "/api/resource/Customer/" + n.replace(" ", "%20"))
    r = erp.create("Customer", {"customer_name": n, "customer_type": "Company", "custom_contact_person": "TEST-Ram Shrestha", "custom_pan_vat": "TEST-123456789"})
    if "_error" in r:
        check("company customer with contact person and PAN/VAT saves", False, str(r.get("msg", ""))[:120]); return
    d = erp.doc("Customer", n)["data"]
    erp.call("DELETE", "/api/resource/Customer/" + n.replace(" ", "%20"))
    gone = "_error" in erp.doc("Customer", n)
    check("company customer with contact person and PAN/VAT saves and reads back (then removed)", d.get("custom_contact_person") == "TEST-Ram Shrestha" and d.get("custom_pan_vat") == "TEST-123456789" and gone)


def test_walkin_customer():
    erp.login()
    d = erp.doc("Customer", "Walk-in").get("data") or {}
    check("customer Walk-in exists (Individual, not disabled)", d.get("customer_type") == "Individual" and not d.get("disabled"), str(d.get("customer_type")))


def test_pos_profile_defaults_to_walkin():
    erp.login()
    p = erp.doc("POS Profile", "TEST-Counter-1")["data"]
    check("POS Profile TEST-Counter-1 default customer = Walk-in", p.get("customer") == "Walk-in", str(p.get("customer")))


def test_walkin_cash_sale():
    # The POS screen fills the customer from the profile when staff pick nobody (an API sale with no customer is refused: customer is mandatory).
    erp.login()
    default = erp.doc("POS Profile", "TEST-Counter-1")["data"].get("customer")
    r = draft_pos_sale(3, customer=default)
    if "_error" in r:
        check("cash sale for the profile's default customer could be made", False, str(r.get("msg", ""))[:120]); return
    d = r["data"]
    drop(d["name"])
    check("a cash sale with the default customer is saved against Walk-in (grand total 3.00)", d["customer"] == "Walk-in" and d["grand_total"] == 3.0, f"{d['customer']} {d['grand_total']}")


def test_walkin_default_undo_restores_old_default():
    import json, subprocess, tempfile
    erp.login()
    tmp = os.path.join(tempfile.mkdtemp(), "m.json")
    json.dump({"created": [], "restore": [["POS Profile", ss.PROFILE, "customer", "TEST-Customer"]]}, open(tmp, "w"))
    subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "undo_selling.py")], check=True, capture_output=True, env={**os.environ, "SELLING_MANIFEST": tmp})
    back = erp.doc("POS Profile", ss.PROFILE)["data"]["customer"]
    ss.setup_walkin()
    now = erp.doc("POS Profile", ss.PROFILE)["data"]["customer"]
    real = [e for e in ss._load()["restore"] if e[:3] == ["POS Profile", ss.PROFILE, "customer"]]
    check("undo gives the profile its old default (TEST-Customer); setup sets Walk-in again; old value is in the manifest", back == "TEST-Customer" and now == "Walk-in" and real and real[0][3] == "TEST-Customer", f"{back} -> {now}")


# ---------- Task 4: credit ----------
import contextlib, urllib.request, http.cookiejar, subprocess, json, datetime
SELLER = "test-seller@example.com"
CM = "Credit Manager"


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


def seller_draft(customer, amount, remarks, paid=0):
    """A POS-style sale of one item at `amount`, made by the seller (a user WITHOUT bypass rights). Draft, nothing submitted."""
    with as_user(SELLER):
        return erp.create("Sales Invoice", {"customer": customer, "company": "Test Pharmacy", "is_pos": 1, "pos_profile": "TEST-Counter-1", "update_stock": 1,
                          "set_warehouse": "Stores - TP", "taxes_and_charges": "Nepal Tax - TP", "remarks": remarks,
                          "items": [{"item_code": "TEST-PARA-500", "qty": 1, "rate": amount, "warehouse": "Stores - TP"}],
                          "payments": [{"mode_of_payment": "Cash", "amount": paid}]})


def seller_submit(name):
    with as_user(SELLER):
        return erp.submit("Sales Invoice", name)


def test_customer_type_default_individual():
    check("new customers default to Individual (retail shop)", customer_meta()["customer_type"].get("default") == "Individual", str(customer_meta()["customer_type"].get("default")))


def test_credit_defaults_on_company():
    erp.login()
    c = erp.doc("Company", "Test Pharmacy")["data"]
    t = erp.doc("Payment Terms Template", ss.CREDIT_TEMPLATE).get("data") or {}
    days = [x.get("credit_days") for x in t.get("terms", [])]
    rest = {tuple(e[:3]): e[3] for e in ss._load().get("restore", [])}
    ok = (c.get("credit_limit") == ss.CREDIT["limit"] == 500 and c.get("payment_terms") == ss.CREDIT_TEMPLATE and days == [ss.CREDIT["days"]] == [30]
          and rest.get(("Company", "Test Pharmacy", "credit_limit")) == 0 and ("Company", "Test Pharmacy", "payment_terms") in rest)
    check("Company default credit limit 500 and credit period 30 days (from CREDIT block); old Company values in the manifest", ok, f"{c.get('credit_limit')} {c.get('payment_terms')} {days}")


def test_credit_manager_role_has_no_users():
    erp.login()
    r = erp.doc("Role", CM).get("data")
    holders = [x["parent"] for x in erp.get("Has Role", fields=["parent"], filters=[["role", "=", CM]], parent="User", limit_page_length=100)["data"] if x["parent"] != "Administrator"]
    check("role Credit Manager exists and nobody holds it", bool(r) and holders == [], str(holders))


def test_credit_controller_is_credit_manager():
    erp.login()
    check("Accounts Settings: only Credit Manager (and Administrator) may exceed a limit", erp.doc("Accounts Settings", "Accounts Settings")["data"].get("credit_controller") == CM)


def test_credit_fields_need_credit_manager():
    erp.login()
    ok, detail = True, {}
    for dt, fields in (("Customer", ("credit_limits", "payment_terms")), ("Company", ("credit_limit", "payment_terms"))):
        m = erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": dt})["docs"][0]
        lv = {f["fieldname"]: f.get("permlevel") for f in m["fields"] if f["fieldname"] in fields}
        perms = {(x["role"], x["permlevel"]): x for x in m["permissions"]}
        cm = perms.get((CM, 1), {})
        detail[dt] = (lv, cm.get("write"), (perms.get(("Sales User", 1)) or {}).get("write"))
        ok = ok and all(v == 1 for v in lv.values()) and len(lv) == len(fields) and cm.get("read") == 1 and cm.get("write") == 1 and not (perms.get(("Sales User", 1)) or {}).get("write")
    check("credit limit / credit period fields (Customer and Company) are editable only with the Credit Manager role", ok, str(detail))


def test_credit_manager_role_controls_limit():
    erp.login()
    if not erp.doc("User", SELLER).get("data"):
        check("seller test user exists", False, "run setup_selling.py"); return
    base = [r["role"] for r in erp.doc("User", SELLER)["data"]["roles"] if r["role"] != CM]

    def seller_sets(limit):
        with as_user(SELLER):
            rows = erp.doc("Customer", "TEST-Credit Co")["data"]["credit_limits"]
            rows[0]["credit_limit"] = limit
            erp.update("Customer", "TEST-Credit Co", {"credit_limits": rows})
        return erp.doc("Customer", "TEST-Credit Co")["data"]["credit_limits"][0]["credit_limit"]

    def put_back():
        rows = erp.doc("Customer", "TEST-Credit Co")["data"]["credit_limits"]
        rows[0]["credit_limit"] = 500
        erp.update("Customer", "TEST-Credit Co", {"credit_limits": rows})
    try:
        put_back()
        without = seller_sets(400)
        erp.update("User", SELLER, {"roles": [{"role": r} for r in base + [CM]]})
        with_role = seller_sets(400)
        put_back()
        erp.update("User", SELLER, {"roles": [{"role": r} for r in base]})
        removed = seller_sets(300)
    finally:
        erp.update("User", SELLER, {"roles": [{"role": r} for r in base]})
        put_back()
    check("seller cannot change the limit; with Credit Manager it can; after removing the role it cannot again (user restored, limit back to 500)",
          without == 500 and with_role == 400 and removed == 500, f"without {without}, with {with_role}, removed {removed}")


def refused_and_cleaned(name, submit_result, customer):
    """True if the server refused the submit because of the credit limit. An unsubmitted draft is always removed; a submitted one is reported."""
    state = erp.doc("Sales Invoice", name)["data"]["docstatus"]
    if state == 1:
        print("WARNING: credit test draft", name, "WAS SUBMITTED; tell the lead")
    else:
        erp.call("DELETE", "/api/resource/Sales%20Invoice/" + name)
    msg = str(submit_result.get("msg", "")).lower()
    return state == 0 and "_error" in submit_result and "credit limit" in msg and (customer.lower() in msg or "extend the credit limits" in msg)


def test_credit_blocked_over_limit():
    erp.login()
    r = seller_draft("TEST-Credit Co", 600, "TEST-verify-over600")
    if "_error" in r:
        check("S3: draft of 600 could be made", False, str(r.get("msg", ""))[:150]); return
    name = r["data"]["name"]
    s = seller_submit(name)
    refused = refused_and_cleaned(name, s, "TEST-Credit Co")
    check("S3: a 600 credit sale over the limit of 500 is refused for a seller (draft removed)", refused, str(s.get("msg", ""))[:100])


def test_credit_s3_unpaid_saved_then_paid():
    """S3: a 300 sale on credit saves as Unpaid (due in 30 days); a Payment Entry of 300 marks it Paid. Made once (submitted documents stay), re-checked on later runs."""
    erp.login()
    ex = erp.get("Sales Invoice", fields=["name", "docstatus"], filters=[["remarks", "=", "TEST-S3-credit-300"], ["docstatus", "=", 1]])["data"]
    if not ex:
        r = seller_draft("TEST-Credit Co", 300, "TEST-S3-credit-300")
        assert "_error" not in r, r
        s = seller_submit(r["data"]["name"])
        if "_error" in s:
            erp.call("DELETE", "/api/resource/Sales%20Invoice/" + r["data"]["name"])
            check("S3: a 300 unpaid sale saves", False, str(s.get("msg", ""))[:150]); return
        name = r["data"]["name"]
        d = erp.doc("Sales Invoice", name)["data"]
        check("S3: 300 unpaid sale saved as Unpaid, outstanding 300", d["status"] == "Unpaid" and d["outstanding_amount"] == 300, f"{d['status']} {d['outstanding_amount']}")
        pe = erp.call("GET", "/api/method/erpnext.accounts.doctype.payment_entry.payment_entry.get_payment_entry", params={"dt": "Sales Invoice", "dn": name})["message"]
        pe.update({"mode_of_payment": "Cash", "reference_no": "TEST-S3", "reference_date": str(datetime.date.today()), "paid_to": pe.get("paid_to")})
        c = erp.create("Payment Entry", pe)
        assert "_error" not in c, c
        erp.submit("Payment Entry", c["data"]["name"])
    else:
        name = ex[0]["name"]
    d = erp.doc("Sales Invoice", name)["data"]
    days = (datetime.date.fromisoformat(str(d["due_date"])) - datetime.date.fromisoformat(str(d["posting_date"]))).days
    pes = erp.get("Payment Entry Reference", fields=["parent", "allocated_amount"], filters=[["reference_name", "=", name]], parent="Payment Entry")["data"]
    check("S3: a Payment Entry of 300 marks it Paid (outstanding 0); due date was 30 days after the bill", d["status"] == "Paid" and d["outstanding_amount"] == 0 and days == 30 and [x["allocated_amount"] for x in pes] == [300.0], f"{d['status']} {d['outstanding_amount']} days {days} {pes}")


def test_walkin_credit_refused():
    erp.login()
    r = seller_draft("Walk-in", 3, "TEST-verify-walkin-credit", paid=0)
    if "_error" in r:
        check("Walk-in credit draft could be made", False, str(r.get("msg", ""))[:150]); return
    name = r["data"]["name"]
    s = seller_submit(name)
    refused = refused_and_cleaned(name, s, "Walk-in")
    check("a sale on credit for Walk-in is refused by the server (Walk-in limit Rs 0.01), draft removed", refused, str(s.get("msg", ""))[:100])


RULE_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pos_patch", "credit_rule.js")


def test_credit_rule_logic_node():
    cases = [("Walk-in", 5, "", True), ("Walk-in", 0, "", False), ("TEST-Credit Co", 5, "", True), ("TEST-Credit Co", 5, "9800000000", False),
             ("TEST-Credit Co", 0, "", False), ("", 5, "9800000000", True), (None, 5, "9800000000", True), ("TEST-Credit Co", 0.004, "", False)]
    if not os.path.exists(RULE_JS):
        check("credit rule (Walk-in or no phone) logic, tested with Node", False, "scripts/pos_patch/credit_rule.js missing"); return
    prog = open(RULE_JS).read() + "\nconst cases=" + json.dumps(cases) + ";console.log(JSON.stringify(cases.map(c=>!!zkCreditRefusal(c[0],c[1],c[2]))));"
    out = subprocess.run(["node", "-e", prog], capture_output=True, text=True)
    got = json.loads(out.stdout or "[]") if out.returncode == 0 else out.stderr[-150:]
    check("credit rule (Walk-in or customer without phone, only when something is unpaid) logic, tested with Node", got == [c[3] for c in cases], str(got))


def test_credit_rule_in_pos_patch_and_client_script():
    erp.login()
    pos = open(pp.PATCHED, encoding="utf-8").read()
    rule = open(RULE_JS).read().strip() if os.path.exists(RULE_JS) else "<missing>"
    cs = erp.doc("Client Script", ss.CS_NAME).get("data") or {}
    check("the same credit rule is inside the patched POS screen (before Complete Order) and the Sales Invoice Client Script",
          rule in pos and "zk_credit_check" in pos and bool(cs.get("enabled")) and rule in (cs.get("script") or "") and cs.get("dt") == "Sales Invoice", f"patch {rule in pos}, script {bool(cs)}")


def test_credit_undo_and_redo():
    """Undo (on a temporary manifest that lists the credit settings) puts ERPNext's own behaviour back; setup then applies it again."""
    erp.login()
    m = ss._load()
    names = [e for e in m["created"] if e[0] == "Property Setter" and e[1].startswith(("Customer-", "Company-"))]  # the credit settings only, never the Item or Manufacturer ones
    rest = [e for e in m["restore"] if (e[0], e[1]) in (("Company", "Test Pharmacy"), ("Accounts Settings", "Accounts Settings"))]
    import tempfile
    tmp = os.path.join(tempfile.mkdtemp(), "m.json")
    json.dump({"created": names, "restore": rest, "reset_perms": ["Customer", "Company"]}, open(tmp, "w"))
    try:
        subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "undo_selling.py")], check=True, capture_output=True, env={**os.environ, "SELLING_MANIFEST": tmp})
        cm = customer_meta()
        c = erp.doc("Company", "Test Pharmacy")["data"]
        acc = erp.doc("Accounts Settings", "Accounts Settings")["data"].get("credit_controller")
        mm = erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": "Customer"})["docs"][0]
        cm_level1 = [x for x in mm["permissions"] if x["role"] == CM and x["permlevel"] == 1]
        undone = (cm["customer_type"].get("default") != "Individual" and cm["credit_limits"].get("permlevel") == 0 and c.get("credit_limit") == 0
                  and not c.get("payment_terms") and not acc and not cm_level1)
        detail = f"default {cm['customer_type'].get('default')}, permlevel {cm['credit_limits'].get('permlevel')}, company limit {c.get('credit_limit')}, controller {acc}, CM rows {len(cm_level1)}"
    finally:
        for attempt in range(6):  # putting the settings back must not be given up on a busy moment (e.g. a full queue)
            try:
                ss.main()
                break
            except Exception as e:
                print("setup after undo failed, retrying:", repr(e)[:100])
                time.sleep(10)
    erp.login()
    cm2 = customer_meta()
    again = (cm2["customer_type"].get("default") == "Individual" and cm2["credit_limits"].get("permlevel") == 1
             and erp.doc("Company", "Test Pharmacy")["data"].get("credit_limit") == 500
             and erp.doc("Accounts Settings", "Accounts Settings")["data"].get("credit_controller") == CM)
    check("undo puts ERPNext's own credit behaviour back (limits, controller, permissions, default); setup applies it again", undone and again, detail)


QUEUE_FIX = "docker start pharma-erp-queue-short-1 pharma-erp-queue-long-1"


def test_queue_workers_running():
    """ERPNext needs its background workers: with them stopped, scheduled jobs pile up and ERPNext starts refusing writes ('QueueOverloaded')."""
    st = {}
    for c in ("pharma-erp-queue-short-1", "pharma-erp-queue-long-1"):
        r = subprocess.run(["docker", "inspect", c, "--format", "{{.State.Running}}"], capture_output=True, text=True)
        st[c] = r.stdout.strip() == "true"
    q = subprocess.run(["docker", "exec", "pharma-erp-redis-queue-1", "redis-cli", "llen", "rq:queue:home-frappe-frappe-bench:default"], capture_output=True, text=True)
    try:
        n = int(q.stdout.strip())
    except ValueError:
        n = -1
    check("both background workers are running and the default queue is under 300 jobs (else run: " + QUEUE_FIX + ")", all(st.values()) and 0 <= n < 300, f"{st} queue {n}")


# ---------- Task 5: Doctor and Prescribed by ----------
def doctor_meta():
    r = erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": "Doctor"})
    return (r.get("docs") or [None])[0]


def test_doctor_doctype():
    erp.login()
    m = doctor_meta()
    if not m:
        check("DocType Doctor exists with doctor_name (required) and nmc_no (optional)", False, "missing"); return
    f = {x["fieldname"]: x for x in m["fields"]}
    perms = {x["role"]: x for x in m["permissions"]}
    ok = (f.get("doctor_name", {}).get("reqd") == 1 and "nmc_no" in f and not f["nmc_no"].get("reqd") and m.get("quick_entry") == 1
          and perms.get("Sales User", {}).get("create") == 1)
    check("DocType Doctor: name required, NMC no. optional, quick entry on, Sales User may create", ok, str({k: v for k, v in f.items() if k in ("doctor_name", "nmc_no")}.keys()))


def test_doctor_nmc_in_quick_entry():
    erp.login()
    m = doctor_meta() or {"fields": []}
    f = {x["fieldname"]: x for x in m["fields"]}
    check("NMC no. is offered (optional) in the quick 'New Doctor' pop-up the POS opens", f.get("nmc_no", {}).get("allow_in_quick_entry") == 1 and not f.get("nmc_no", {}).get("reqd"), str(f.get("nmc_no", {}).get("allow_in_quick_entry")))


def test_doctor_permissions_no_delete_for_counter_staff():
    erp.login()
    m = doctor_meta() or {"permissions": []}
    perms = {x["role"]: x for x in m["permissions"]}
    want = {"Sales User": (1, 1, 1, 0), "Accounts User": (1, 0, 0, 0), "Stock User": (1, 0, 0, 0), "Sales Manager": (1, 1, 1, 1), "System Manager": (1, 1, 1, 1)}
    got = {r: tuple(int(perms.get(r, {}).get(k) or 0) for k in ("read", "write", "create", "delete")) for r in want}
    check("Doctor permissions (read, write, create, delete): Sales User 1,1,1,0; Accounts/Stock User read only; delete only Sales Manager and System Manager", got == want, str(got))
    n = "TEST-Dr Perm Check"
    erp.call("DELETE", "/api/resource/Doctor/" + n.replace(" ", "%20"))
    with as_user(SELLER):
        c = erp.create("Doctor", {"doctor_name": n})
        u = erp.update("Doctor", n, {"nmc_no": "TEST-999"}) if "_error" not in c else c
        d = erp.call("DELETE", "/api/resource/Doctor/" + n.replace(" ", "%20"))
    still = (erp.doc("Doctor", n).get("data") or {}).get("nmc_no")
    erp.call("DELETE", "/api/resource/Doctor/" + n.replace(" ", "%20"))
    check("a Sales User can create and edit a doctor but cannot delete one (test doctor removed by an administrator)",
          "_error" not in c and "_error" not in u and "_error" in d and still == "TEST-999", f"create {c.get('_error')}, edit {u.get('_error')}, delete {d.get('_error')}, kept {still}")


def test_sales_user_can_create_doctor():
    erp.login()
    n = "TEST-Dr Made By Seller"
    erp.call("DELETE", "/api/resource/Doctor/" + n.replace(" ", "%20"))
    with as_user(SELLER):
        r = erp.create("Doctor", {"doctor_name": n})
    ok = "_error" not in r
    erp.call("DELETE", "/api/resource/Doctor/" + n.replace(" ", "%20"))
    check("a Sales User can add a new doctor on the spot (name only, NMC number optional); test doctor removed", ok, str(r.get("msg", ""))[:100])


def test_prescribed_by_field():
    erp.login()
    f = erp.doc("Custom Field", "Sales Invoice-custom_prescribed_by").get("data") or {}
    check("Sales Invoice has an optional 'Prescribed by' link to Doctor", f.get("fieldtype") == "Link" and f.get("options") == "Doctor" and not f.get("reqd"), str(f.get("fieldtype")))


def _doctor():
    n = "TEST-Dr Sharma"
    if not erp.doc("Doctor", n).get("data"):
        r = erp.create("Doctor", {"doctor_name": n, "nmc_no": "TEST-12345"})
        assert "_error" not in r, r
    ss.manifest_add("Doctor", n)
    return n


def test_doctor_saved_on_pos_sale():
    erp.login()
    n = _doctor()
    body = {"customer": "TEST-Customer", "company": "Test Pharmacy", "is_pos": 1, "pos_profile": "TEST-Counter-1", "update_stock": 1, "set_warehouse": "Stores - TP",
            "taxes_and_charges": "Nepal Tax - TP", "remarks": "TEST-verify-scratch", "custom_prescribed_by": n,
            "items": [{"item_code": "TEST-PARA-500", "qty": 1, "rate": 3, "warehouse": "Stores - TP"}], "payments": [{"mode_of_payment": "Cash", "amount": 3}]}
    r = erp.create("Sales Invoice", body)
    if "_error" in r:
        check("a sale with a doctor picked saves", False, str(r.get("msg", ""))[:120]); return
    got = erp.doc("Sales Invoice", r["data"]["name"])["data"].get("custom_prescribed_by")
    drop(r["data"]["name"])
    check("the doctor picked on a POS sale is saved on the invoice (then scratch draft removed)", got == n, str(got))


def test_doctor_blank_ok():
    erp.login()
    r = draft_pos_sale(3)
    if "_error" in r:
        check("a sale with no doctor saves", False, str(r.get("msg", ""))[:120]); return
    got = erp.doc("Sales Invoice", r["data"]["name"])["data"].get("custom_prescribed_by")
    drop(r["data"]["name"])
    check("a sale with no doctor picked saves fine and the field stays empty", not got, str(got))


def test_patch_v2_has_doctor_box():
    p = open(pp.PATCHED, encoding="utf-8").read()
    served = ""
    try:
        served = pp.served_text()
    except Exception:
        pass
    ok = pp.MARKER == "/* ZUNKIREE-POS-PATCH v2 */" and p.startswith(pp.MARKER) and "custom_prescribed_by" in p and 'options:"Doctor"' in p and pp.MARKER in served
    check("patched POS screen is v2: has the 'Prescribed by' doctor box and is the one served", ok, f"marker {pp.MARKER[:30]}")


# ---------- Task 6: return policy, branch ----------
POLICY_WORDING = ("Return & Refund Policy: The original bill is mandatory for all eligible returns or refunds within 15 days of purchase. "
                  "Cold chain medicines are non-returnable and non-exchangeable.")


def _plain(html):
    import html as h, re
    return re.sub(r"\s+", " ", h.unescape(re.sub(r"<[^>]+>", " ", html or ""))).strip()


def test_return_policy_record():
    erp.login()
    t = erp.doc("Terms and Conditions", ss.POLICY).get("data") or {}
    check("Terms and Conditions 'TEST-Return Policy' holds exactly the user's wording from their bill (docs/bill-reference-inventree.txt)",
          bool(t) and t.get("selling") == 1 and _plain(t.get("terms")) == POLICY_WORDING, _plain(t.get("terms"))[:70])


def test_pos_profile_has_policy_and_branch():
    erp.login()
    p = erp.doc("POS Profile", ss.PROFILE)["data"]
    f = erp.doc("Custom Field", "POS Profile-custom_branch_name").get("data") or {}
    rest = [e for e in ss._load()["restore"] if e[:3] == ["POS Profile", ss.PROFILE, "tc_name"]]
    check("POS Profile: default terms = the return policy, branch name 'Main Branch' (custom field), old terms value kept in the manifest",
          p.get("tc_name") == ss.POLICY and f.get("fieldtype") == "Data" and p.get("custom_branch_name") == "Main Branch" and len(rest) == 1, f"{p.get('tc_name')} {p.get('custom_branch_name')} {rest}")


def test_policy_on_sale():
    erp.login()
    r = draft_pos_sale(3, customer="Walk-in")
    if "_error" in r:
        check("a POS sale could be made for the policy test", False, str(r.get("msg", ""))[:120]); return
    d = r["data"]
    drop(d["name"])
    check("a POS sale carries the return policy text in its terms (and the policy name)", d.get("tc_name") == ss.POLICY and _plain(d.get("terms")) == POLICY_WORDING, f"{d.get('tc_name')} / {_plain(d.get('terms'))[:40]}")


# ---------- run lock ----------
def test_run_lock():
    import tempfile
    path = os.path.join(tempfile.mkdtemp(), ".lock")
    runlock.acquire("first", path)
    try:
        runlock.acquire("second", path)
        second = "accepted (wrong)"
    except runlock.Busy as e:
        second = str(e)
    runlock.release(path)
    runlock.acquire("third", path)
    runlock.release(path)
    # a stale lock (older than 15 minutes) and a lock whose process is gone are taken over
    json.dump({"who": "old", "pid": os.getpid(), "since": time.time() - 16 * 60}, open(path, "w"))
    try:
        runlock.acquire("after-stale", path); stale_ok = True
    except runlock.Busy:
        stale_ok = False
    runlock.release(path)
    json.dump({"who": "dead", "pid": 2 ** 22 + 12345, "since": time.time()}, open(path, "w"))
    try:
        runlock.acquire("after-dead", path); dead_ok = True
    except runlock.Busy:
        dead_ok = False
    runlock.release(path)
    check("run lock: a second run is refused with a clear message; stale (15 min) and dead-process locks are taken over; release works",
          "another verify run is active: first" in second and stale_ok and dead_ok and not os.path.exists(path), second[:80])


# ---------- print rendering helper (Tasks 6-8) ----------
def render(invoice, print_format):
    """The invoice as printed: HTML from ERPNext's own print view (whitelisted frappe.www.printview.get_html_and_style)."""
    r = erp.call("GET", "/api/method/frappe.www.printview.get_html_and_style", params={"doc": "Sales Invoice", "name": invoice, "print_format": print_format})
    if "_error" in r:
        return "ERROR " + str(r.get("msg", ""))
    return (r.get("message") or {}).get("html", "")


def test_print_can_show_owner_full_name():
    """'Dispensed By' needs the user's FULL NAME; the invoice owner is an email. A print format must be able to turn it into a name."""
    erp.login()
    name = "TEST-probe owner name"
    erp.call("DELETE", "/api/resource/Print%20Format/" + name.replace(" ", "%20"))
    inv = erp.get("Sales Invoice", fields=["name"], filters=[["owner", "=", SELLER], ["docstatus", "=", 1]], limit_page_length=1)["data"]
    if not inv:
        check("print can show the invoice owner's full name", False, "no submitted invoice made by the seller"); return
    r = erp.create("Print Format", {"name": name, "doc_type": "Sales Invoice", "print_format_type": "Jinja", "custom_format": 1, "standard": "No",
                                    "html": "<div id='by'>BY={{ frappe.get_fullname(doc.owner) }}</div>"})
    try:
        html = render(inv[0]["name"], name) if "_error" not in r else "ERROR " + str(r.get("msg"))
    finally:
        erp.call("DELETE", "/api/resource/Print%20Format/" + name.replace(" ", "%20"))
    check("a print format shows the owner's FULL NAME (frappe.get_fullname), not the email (probe format removed)", "BY=TEST Seller" in html and "test-seller@" not in html.split("BY=")[-1][:40], html[:100].replace("\n", " "))


# ---------- Task 7: B.S. date and amount in words (Jinja) ----------
BS_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bs_table.json")
BS_MACROS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "print", "bs_macros.html")


def bs_reference(table):
    """Independent reference: convert an AD date to B.S. from the table with plain Python (cumulative days from the anchor)."""
    anchor = datetime.date.fromisoformat(table["anchor"]["ad"])
    years = sorted(int(y) for y in table["verified_years"])
    def conv(d):
        n = (d - anchor).days
        if n < 0:
            return ""
        for y in years:
            months = table["verified_years"][str(y)]
            if n < sum(months):
                for i, m in enumerate(months):
                    if n < m:
                        return f"{y:04d}/{i + 1:02d}/{n + 1:02d}"
                    n -= m
            n -= sum(months)
        return ""
    return conv


def test_bs_table_file():
    if not os.path.exists(BS_JSON):
        check("bs_table.json exists: verified years 2080-2084 (all sources agree), anchor, unverified years flagged", False, "missing"); return
    t = json.load(open(BS_JSON))
    vy = t["verified_years"]
    ok = (sorted(vy) == ["2080", "2081", "2082", "2083", "2084"] and all(len(m) == 12 and all(29 <= x <= 32 for x in m) and sum(m) in (365, 366) for m in vy.values())
          and t["anchor"] == {"bs": "2080-01-01", "ad": "2023-04-14"} and t["verified_until_ad"] == "2028-04-12"
          and all(y not in vy for y in t["unverified_years"]) and all("note" in x and "days" in x for x in t["unverified_years"].values()))
    conv = bs_reference(t)
    known = (conv(datetime.date(2026, 11, 2)) == "2083/07/16" and conv(datetime.date(2026, 12, 3)) == "2083/08/17" and conv(datetime.date(2026, 4, 14)) == "2083/01/01")
    check("bs_table.json: verified 2080-2084 only, anchor 1 Baisakh 2080 = 2023-04-14, ends 2028-04-12; unverified years flagged; the user's two dates and 1 Baisakh 2083 come out right", ok and known, str(sorted(vy)))
    check("anchor cross-check recorded: 1 Baisakh 2000 B.S. = 14 Apr 1943 (the plan said 13 Apr; the user's two dates prove 14)", t.get("anchor_check", {}).get("2000-01-01") == "1943-04-14", str(t.get("anchor_check")))


def test_bs_table_runway():
    """Loud failure when the confirmed B.S. table is about to run out (it ends 12 Apr 2028): printing blank dates would be noticed too late."""
    if not os.path.exists(BS_JSON):
        check("B.S. table runway", False, "missing"); return
    end = datetime.date.fromisoformat(json.load(open(BS_JSON))["verified_until_ad"])
    left = (end - datetime.date.today()).days
    if left < 365:
        print(f"WARNING: the confirmed B.S. table ends {end} ({left} days left). It must be extended before April 2028; the accountant or the user decides on projected years.")
    check(f"B.S. table has at least 180 days left (ends {end}, {left} days left; must be extended before April 2028)", left >= 180, f"{left} days")


def test_bs_macros_in_sync():
    import build_bs_macros as bm
    ok = os.path.exists(BS_MACROS) and os.path.exists(BS_JSON) and open(BS_MACROS, encoding="utf-8").read() == bm.macros_text(json.load(open(BS_JSON)))
    check("scripts/print/bs_macros.html is exactly what build_bs_macros.py makes from bs_table.json (one home for the table)", ok)


def probe(body):
    """Renders `body` (Jinja) after the B.S. macros through ERPNext's own print view, with a throw-away print format. Returns the HTML."""
    erp.login()
    name = "TEST-probe bs"
    erp.call("DELETE", "/api/resource/Print%20Format/" + name.replace(" ", "%20"))
    inv = erp.get("Sales Invoice", fields=["name"], filters=[["docstatus", "=", 1]], limit_page_length=1)["data"][0]["name"]
    macros = open(BS_MACROS, encoding="utf-8").read() if os.path.exists(BS_MACROS) else ""
    r = erp.create("Print Format", {"name": name, "doc_type": "Sales Invoice", "print_format_type": "Jinja", "custom_format": 1, "standard": "No", "html": macros + body})
    try:
        return render(inv, name) if "_error" not in r else "ERROR " + str(r.get("msg"))
    finally:
        erp.call("DELETE", "/api/resource/Print%20Format/" + name.replace(" ", "%20"))


def _cells(html, n):
    import re
    return [m for m in re.findall(r"\[\[(.*?)\]\]", html, flags=re.S)][:n]


def test_bs_dates_render():
    cases = [("2026-11-02", "2083/07/16"), ("2026-12-03", "2083/08/17"), ("2026-04-13", "2082/12/30"), ("2026-04-14", "2083/01/01"),
             ("2027-04-13", "2083/12/30"), ("2027-04-14", "2084/01/01"), ("2023-04-14", "2080/01/01"), ("2028-04-12", "2084/12/30"),
             ("2023-04-13", ""), ("2028-04-13", ""), ("2100-01-01", ""), ("1990-05-05", ""), ("", "")]
    body = "".join(f"[[{{{{ bs_date('{d}') }}}}]]" for d, _ in cases)
    got = _cells(probe(body), len(cases))
    check("B.S. date: the user's two dates, last day of a B.S. year and 1 Baisakh, both ends of the table; dates outside print BLANK, never a wrong date",
          got == [w for _, w in cases], str(list(zip([d for d, _ in cases], got))[:13]))


def test_bs_every_day_matches_reference():
    if not os.path.exists(BS_JSON):
        check("every day of the table", False, "missing"); return
    t = json.load(open(BS_JSON))
    conv = bs_reference(t)
    start = datetime.date(2023, 4, 14)
    days = (datetime.date(2028, 4, 12) - start).days + 1
    body = "{% for i in range(" + str(days + 2) + ") %}[[{{ bs_date(frappe.utils.add_days('2023-04-14', i)) }}]]{% endfor %}"
    got = _cells(probe(body), days + 2)
    want = [conv(start + datetime.timedelta(days=i)) for i in range(days + 2)]
    bad = [(i, got[i] if i < len(got) else None, want[i]) for i in range(len(want)) if i >= len(got) or got[i] != want[i]][:3]
    check(f"B.S. date: all {days} days from 14 Apr 2023 to 12 Apr 2028 match the Python reference, and the two days after the table are blank", len(got) == len(want) and not bad and want[-1] == "" and want[-3] != "", str(bad))


WORD_CASES = [(0, "RUPEES ZERO ONLY."), (1, "RUPEES ONE ONLY."), (99, "RUPEES NINETY NINE ONLY."), (100, "RUPEES ONE HUNDRED ONLY."),
              (1000, "RUPEES ONE THOUSAND ONLY."), (99999, "RUPEES NINETY NINE THOUSAND NINE HUNDRED NINETY NINE ONLY."),
              (100000, "RUPEES ONE LAKH ONLY."), (125000, "RUPEES ONE LAKH TWENTY FIVE THOUSAND ONLY."), (10000000, "RUPEES ONE CRORE ONLY."),
              (192.0, "RUPEES ONE HUNDRED NINETY TWO ONLY."), (192.5, "RUPEES ONE HUNDRED NINETY TWO AND FIFTY PAISA ONLY."),
              (0.5, "RUPEES ZERO AND FIFTY PAISA ONLY."), (0.01, "RUPEES ZERO AND ONE PAISA ONLY."), (50, "RUPEES FIFTY ONLY."),
              (1234567890.05, "RUPEES ONE HUNDRED TWENTY THREE CRORE FORTY FIVE LAKH SIXTY SEVEN THOUSAND EIGHT HUNDRED NINETY AND FIVE PAISA ONLY."),
              (1000000000000, "")]


def test_amount_in_words():
    body = "".join(f"[[{{{{ words({a!r}) }}}}]]" for a, _ in WORD_CASES)
    got = _cells(probe(body), len(WORD_CASES))
    bad = [(a, g, w) for (a, w), g in zip(WORD_CASES, got) if g != w]
    check("amount in words (Nepali grouping, bill wording): 0, 1, 99, 100, 1,000, 99,999, 1,00,000, 1,25,000, 1,00,00,000, 192.00, 192.50, paise, 123 crore; too large prints blank",
          len(got) == len(WORD_CASES) and not bad, str(bad[:2]))


# ---------- Task 8: the bill (print format) ----------
BILL = "Zunkiree Bill"


def bill_draft(rate=100, qty=1, customer="Walk-in", remarks="", doctor=None, paid=None, item="TEST-PARA-500", discount=0, rows=1, via_pos=False, posting_date=None):
    """A throw-away POS draft for printing. Caller removes it with drop()."""
    body = {"customer": customer, "company": "Test Pharmacy", "is_pos": 1, "pos_profile": "TEST-Counter-1", "update_stock": 1, "set_warehouse": "Stores - TP",
            "taxes_and_charges": "Nepal Tax - TP", "remarks": remarks,
            "items": [{"item_code": item, "qty": qty, "rate": rate, "warehouse": "Stores - TP"} for _ in range(rows)],
            "payments": [{"mode_of_payment": "Cash", "amount": rate * qty * rows if paid is None else paid}]}
    if posting_date:
        body["set_posting_time"] = 1
        body["posting_date"] = posting_date
    if via_pos:
        body["is_created_using_pos"] = 1  # what the real POS screen sets; ERPNext checks the open POS session only for such invoices
    if discount:
        body["apply_discount_on"] = "Grand Total"
        body["discount_amount"] = discount
        body["payments"][0]["amount"] = (rate * qty * rows - discount) if paid is None else paid
    if doctor:
        body["custom_prescribed_by"] = doctor
    r = erp.create("Sales Invoice", body)
    assert "_error" not in r, r
    return r["data"]["name"]


def text_of(html):
    import re, html as h
    t = re.sub(r"<style.*?</style>", " ", html or "", flags=re.S)
    t = t.replace("\n", " ")  # source line breaks are not line breaks on paper; rows, <br> and blocks are
    t = re.sub(r"<br\s*/?>|</tr>|</p>|</div>", "\n", t)
    t = h.unescape(re.sub(r"<[^>]+>", " ", t))
    return "\n".join(re.sub(r"[ \t\xa0]+", " ", ln).strip() for ln in t.split("\n") if ln.strip())


def bill_rows(t):
    """The bill's item rows as one text each: a row may carry the Generic Name on a second line."""
    import re
    return [c.replace("\n", " ") for c in re.split(r"\n(?=\d+\. )", t.split("\nTOTAL")[0]) if re.match(r"\d+\. ", c)]


def bill_text(name):
    return text_of(render(name, BILL))


def test_bill_print_format_installed():
    erp.login()
    f = erp.doc("Print Format", BILL).get("data") or {}
    ps = erp.doc("Property Setter", "Sales Invoice-main-default_print_format").get("data") or {}
    prof = erp.doc("POS Profile", ss.PROFILE)["data"].get("print_format")
    check("Print Format 'Zunkiree Bill' (Jinja, Sales Invoice) is installed and is the default for Sales Invoice and the POS print",
          f.get("print_format_type") == "Jinja" and f.get("doc_type") == "Sales Invoice" and ps.get("value") == BILL and prof == BILL, f"{bool(f)} {ps.get('value')} {prof}")


def test_bill_s1_totals_and_words():
    erp.login()
    n = bill_draft(100)
    try:
        t = bill_text(n)
    finally:
        drop(n)
    ok = all(s in t for s in ("TOTAL : 100.00", "DISCOUNT : 0.00", "VAT 13% : 11.50", "ROUNDING : 0.00", "NET AMOUNT : 100.00", "In Words : RUPEES ONE HUNDRED ONLY."))
    order = [t.find(s) for s in ("TOTAL :", "DISCOUNT :", "VAT 13% :", "ROUNDING :", "NET AMOUNT :")]
    check("bill S1: TOTAL 100.00, DISCOUNT 0.00, VAT 13% 11.50, ROUNDING 0.00, NET AMOUNT 100.00, in words, rows in that order", ok and order == sorted(order) and min(order) > 0, t[-400:].replace("\n", " | ")[:200])


def test_bill_rounding_row():
    erp.login()
    n = bill_draft(3.39)
    try:
        t = bill_text(n)
    finally:
        drop(n)
    check("bill: a Rs 3.39 sale shows ROUNDING -0.39 on its own line and NET AMOUNT 3.00, in words THREE", "ROUNDING : -0.39" in t and "NET AMOUNT : 3.00" in t and "RUPEES THREE ONLY." in t, t[-300:].replace("\n", " | ")[:200])


def test_bill_names_not_codes():
    erp.login()
    n = bill_draft(100)
    try:
        t = bill_text(n)
    finally:
        drop(n)
    pn = erp.doc("Item", "TEST-PARA-500")["data"]["item_name"]
    check("bill prints the item's Product Name (the Item Code is not printed: static test_product_name_not_item_code_shown)", pn in t, pn)


def test_bill_walkin_has_no_customer_lines_real_customer_has():
    erp.login()
    n = bill_draft(100, customer="Walk-in")
    try:
        walk = bill_text(n)
    finally:
        drop(n)
    real = bill_text("ACC-SINV-2026-00010")
    import re
    no_lines = not re.search(r"^(Name|Add|Contact) *:", walk, flags=re.M)
    has_lines = re.search(r"^Name *: *TEST-Credit Co", real, flags=re.M) and re.search(r"^Contact *: *9800000000", real, flags=re.M)
    check("bill: a Walk-in sale has no Name/Add/Contact lines; a real customer shows Name and Contact", no_lines and bool(has_lines), "")


def test_bill_doctor_and_remark_only_when_set():
    erp.login()
    plain = bill_draft(100, remarks="")
    withd = bill_draft(100, remarks="TEST-remark on bill", doctor="TEST-Dr Sharma")
    try:
        a, b = bill_text(plain), bill_text(withd)
    finally:
        drop(plain); drop(withd)
    saved = bill_text("ACC-SINV-2026-00023")
    ok = ("Prescribed by" not in a and "Remark" not in a and "Prescribed by : TEST-Dr Sharma (NMC TEST-12345)" in b and "Remark : TEST-remark on bill" in b
          and "Prescribed by : TEST-Dr Browser" in saved and "(NMC" not in saved.split("Prescribed by")[1].split("\n")[0])
    check("bill: 'Prescribed by' (with NMC only when saved) and 'Remark' print only when set", ok, "")


def test_bill_fixed_lines_and_policy():
    erp.login()
    n = bill_draft(100)
    try:
        t = bill_text(n)
    finally:
        drop(n)
    pol = POLICY_WORDING
    ok = all(s in t for s in ("INVOICE", "CUSTOMER COPY", "E. & O. E.", "Dispensed By :", "Printed :", "Received By :", "Branch : Main Branch", "Payment Mode : Cash", pol))
    check("bill: INVOICE, CUSTOMER COPY, return policy (user's wording), E. & O. E., Dispensed By, Printed, Received By, Branch, Payment Mode", ok, [s for s in ("INVOICE", "CUSTOMER COPY", "E. & O. E.", "Dispensed By :", "Printed :", "Received By :", "Branch : Main Branch", "Payment Mode : Cash", pol) if s not in t][:3].__repr__())


def test_bill_dates_time_and_dispenser():
    erp.login()
    t = bill_text("ACC-SINV-2026-00013")       # 2026-12-03 9:00:1 (unpadded), made by test-seller, credit
    ok = ("Date (B.S.) : 2083/08/17" in t and "Date (A.D.) : 03-12-2026" in t and "Time : 09:00:01 AM" in t and "Dispensed By : TEST Seller" in t)
    t2 = bill_text("ACC-SINV-2026-00010")
    ok2 = "Date (B.S.) : 2083/08/17" in t2 and "Date (A.D.) : 03-12-2026" in t2
    check("bill: B.S. 2083/08/17 and A.D. 03-12-2026 for the user's date, 12-hour time from an unpadded stored time, Dispensed By = the user's FULL NAME", ok and ok2, t[:300].replace("\n", " | ")[:200])


def test_bill_credit_rows_and_payment_mode():
    erp.login()
    credit = bill_text("ACC-SINV-2026-00010")      # unpaid credit sale, outstanding 7
    cash = bill_text("ACC-SINV-2026-00023")        # paid in cash
    ok = ("PAID :" in credit and "BALANCE : 7.00" in credit and "Payment Mode : Credit" in credit and "PAID :" not in cash and "BALANCE :" not in cash and "Payment Mode : Cash" in cash)
    check("bill: Paid and Balance rows and Payment Mode Credit only on the credit bill; the cash bill has neither", ok, "")


def _shop():
    """What the bill header must show: the real shop details from the untracked .env when set there, else the TEST placeholders."""
    addr = [x.strip() for x in (erp.setting("SHOP_ADDRESS") or "").split(",") if x.strip()]
    return {"name": erp.setting("SHOP_NAME") or "Test Pharmacy", "addr": addr or ["Buspark", "Kathmandu"], "dda": erp.setting("SHOP_DDA") or ss.DDA,
            "pan": erp.setting("SHOP_PAN") or ss.PAN, "phone": erp.setting("SHOP_PHONE") or ss.PHONE, "real": bool(erp.setting("SHOP_NAME"))}


def test_bill_header_from_company():
    erp.login()
    n = bill_draft(100)
    try:
        t = bill_text(n)
    finally:
        drop(n)
    head = t.split("INVOICE")[0]
    s = _shop()
    ok = (s["name"] in head and all(a in head for a in s["addr"]) and "DDA No: " + s["dda"] in head and "PAN: " + s["pan"] in head and "Phone: " + s["phone"] in head
          and (not s["real"] or ("Test Pharmacy" not in head and "TEST-" not in head)))
    check("bill header: the shop name, address, DDA No, PAN and phone printed are the real shop details from the untracked .env (TEST placeholders only when .env has none); the Company is not renamed",
          ok and erp.doc("Company", "Test Pharmacy").get("data") is not None, head[:160].replace("\n", " | ") if not s["real"] else "real values shown (not echoed here)")


def test_setup_does_not_put_test_placeholders_back():
    import print_format
    erp.login()
    s = _shop()
    if not s["real"]:
        check("setup keeps real shop details (skipped: no SHOP_* in .env)", True, "skipped"); return
    c0 = erp.doc("Company", "Test Pharmacy")["data"]
    real = (c0.get("tax_id"), c0.get("phone_no"), c0.get("custom_dda_no"), c0.get("custom_shop_name"))
    print_format.setup_bill()                                     # re-run: real values must not be overwritten by TEST placeholders
    c1 = erp.doc("Company", "Test Pharmacy")["data"]
    kept = (c1.get("tax_id"), c1.get("phone_no"), c1.get("custom_dda_no"), c1.get("custom_shop_name")) == real == (s["pan"], s["phone"], s["dda"], s["name"])
    erp.update("Company", "Test Pharmacy", {"phone_no": "TEST-phone-left-over"})   # a TEST value is replaced by the real one
    print_format.setup_bill()
    filled = erp.doc("Company", "Test Pharmacy")["data"].get("phone_no") == s["phone"]
    erp.update("Company", "Test Pharmacy", {"phone_no": "+977-1234567"})       # a value somebody typed by hand is left alone
    print_format.setup_bill()
    left = erp.doc("Company", "Test Pharmacy")["data"].get("phone_no") == "+977-1234567"
    erp.update("Company", "Test Pharmacy", {"phone_no": s["phone"]})
    check("re-running the setup never puts the TEST placeholders back over the real shop details: it only fills a field that is empty or still a TEST value, and leaves a hand-typed value", kept and filled and left, f"kept {kept} filled {filled} left {left}")


def test_shop_details_undo_and_redo():
    import tempfile, print_format
    erp.login()
    m = ss._load()
    rest = [e for e in m["restore"] if (e[0] == "Company" and e[2] in ("tax_id", "phone_no", "custom_dda_no", "custom_shop_name")) or (e[0] == "Address" and e[2] in ("address_line1", "address_line2", "city"))]
    s = _shop()
    if not s["real"] or not rest:
        check("shop details undo/redo (skipped: nothing real set)", True, "skipped"); return
    tmp = os.path.join(tempfile.mkdtemp(), "m.json")
    json.dump({"created": [], "restore": rest}, open(tmp, "w"))
    try:
        subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "undo_selling.py")], check=True, capture_output=True, env={**os.environ, "SELLING_MANIFEST": tmp})
        c = erp.doc("Company", "Test Pharmacy")["data"]
        a = erp.doc("Address", erp.doc("POS Profile", ss.PROFILE)["data"]["company_address"])["data"]
        back = (c.get("tax_id") != s["pan"] and c.get("phone_no") != s["phone"] and c.get("custom_dda_no") != s["dda"] and not c.get("custom_shop_name")
                and (a.get("address_line1") or "").strip() == "Buspark")  # the original state: no real value left
    finally:
        for _ in range(4):
            try:
                print_format.setup_bill()
                break
            except Exception as e:
                print("re-apply failed, retrying:", repr(e)[:80]); time.sleep(6)
    c2 = erp.doc("Company", "Test Pharmacy")["data"]
    again = (c2.get("tax_id"), c2.get("phone_no"), c2.get("custom_dda_no"), c2.get("custom_shop_name")) == (s["pan"], s["phone"], s["dda"], s["name"])
    check("undo takes the real details off the Company and the Address (original values back, printed shop name empty); applying again restores the real details", back and again, f"back {back} again {again}")


def test_bill_table_columns_and_monospace():
    erp.login()
    n = bill_draft(100)
    try:
        html = render(n, BILL)
    finally:
        drop(n)
    t = text_of(html)
    row = [ln for ln in t.split("\n") if ln.startswith("1.")]
    ok = ("Sn." in t and "Particular" in t and "Batch" in t and "Expiry" in t and "Qty" in t and "Rate" in t and "Amount" in t and row and "100.00" in row[0]
          and "Courier" in html and "dashed" in html)
    check("bill: table Sn./Particular/Batch/Expiry/Qty/Rate/Amount, a numbered row, monospaced (Courier) with dashed lines", bool(ok), str(row[:1]))


def test_bill_remark_above_policy():
    erp.login()
    n = bill_draft(100, remarks="TEST-remark placement")
    try:
        t = bill_text(n)
    finally:
        drop(n)
    i_words, i_rem, i_pol, i_eoe = t.find("In Words :"), t.find("Remark : TEST-remark placement"), t.find("Return & Refund Policy"), t.find("E. & O. E.")
    check("bill: the Remark line sits after 'In Words' and above the return policy, E. & O. E. last of the three", 0 < i_words < i_rem < i_pol < i_eoe, f"{i_words} {i_rem} {i_pol} {i_eoe}")


def test_bill_discount_forces_signed_rounding():
    erp.login()
    n = bill_draft(100, discount=10.5)
    try:
        t = bill_text(n)
    finally:
        drop(n)
    check("bill: a Rs 10.50 discount shows DISCOUNT : 10.50, a signed ROUNDING : 0.50 and NET AMOUNT : 90.00 (in words NINETY)",
          "DISCOUNT : 10.50" in t and "ROUNDING : 0.50" in t and "NET AMOUNT : 90.00" in t and "RUPEES NINETY ONLY." in t, t[-380:].replace("\n", " | ")[:220])


def test_bill_twelve_items_one_page():
    erp.login()
    n = bill_draft(5, rows=12)
    try:
        html = render(n, BILL)
    finally:
        drop(n)
    t = text_of(html)
    import re
    rows = [ln for ln in t.split("\n") if re.match(r"^\d+\. ", ln)]
    ok = len(rows) == 12 and rows[-1].startswith("12.") and "NET AMOUNT : 60.00" in t and t.find("12.") < t.find("TOTAL :")
    css = ("page-break-inside" in html) and ("@page" in html) and ("A4" in html)
    check("bill: a 12-item bill prints all 12 numbered rows, then the totals; A4 page rules keep rows and the totals block from splitting", ok and css, f"rows {len(rows)} css {css}")


def test_bill_shows_batch_and_expiry():
    erp.login()
    t = bill_text("ACC-SINV-2026-00023")
    row = [ln for ln in t.split("\n") if ln.startswith("1. ")]
    check("bill: the batch (from the stock bundle) and Expiry as MM/YYYY print on the row (TEST-PARA-500-P1, 09/2027)", bool(row) and "TEST-PARA-500-P1" in row[0] and "09/2027" in row[0], str(row[:1]))


def _batch_receipt(remarks, item, code, expiry, qty):
    ex = erp.get("Purchase Receipt", fields=["name"], filters=[["remarks", "=", remarks], ["docstatus", "=", 1]])["data"]
    if ex:
        return
    b = f"{item}-{code}"
    if not erp.doc("Batch", b).get("data"):
        assert "_error" not in erp.create("Batch", {"batch_id": b, "item": item, "expiry_date": expiry})
    r = erp.create("Purchase Receipt", {"supplier": "TEST-Supplier", "company": "Test Pharmacy", "remarks": remarks, "items": [{
        "item_code": item, "qty": qty, "received_qty": qty, "rate": 2, "warehouse": "Stores - TP", "use_serial_batch_fields": 1, "batch_no": b,
        "custom_batch_code": code, "custom_expiry_date": expiry, "custom_paid_qty": qty, "custom_bonus_qty": 0, "custom_bill_rate": 2}]})
    assert "data" in r, r
    assert "_error" not in erp.submit("Purchase Receipt", r["data"]["name"])


def test_s2_earliest_expiry_batch_first():
    """S2 (spec 12): two batches, the EARLIER expiry received LATER and holding 1 unit, the later expiry 10 units; selling 3 takes 1 from the
    earlier-expiry batch and 2 from the other (a first-in-first-out pick would take all 3 from the batch received first). Made once."""
    erp.login()
    item = "TEST-S2-FIFO"
    if not erp.doc("Item", item).get("data"):
        r = erp.create("Item", {"item_code": item, "item_name": "TEST-S2-FIFO 10 mg", "item_group": "Medicine", "stock_uom": "Nos", "is_stock_item": 1, "has_batch_no": 1})
        assert "_error" not in r, r
    _batch_receipt("TEST-s2-recv-E2", item, "E2", "2028-01-31", 10)
    time.sleep(1.2)
    _batch_receipt("TEST-s2-recv-E1", item, "E1", "2027-01-31", 1)
    ex = erp.get("Sales Invoice", fields=["name"], filters=[["remarks", "=", "TEST-S2-sale"], ["docstatus", "=", 1]])["data"]
    if not ex:
        n = bill_draft(5, qty=3, item=item, remarks="TEST-S2-sale", customer="TEST-Customer")
        s = erp.submit("Sales Invoice", n)
        if "_error" in s:
            drop(n)
            check("S2: the sale of 3 could be submitted", False, str(s.get("msg", ""))[:150]); return
        ex = [{"name": n}]
    inv = erp.doc("Sales Invoice", ex[0]["name"])["data"]
    bundle = erp.doc("Serial and Batch Bundle", inv["items"][0]["serial_and_batch_bundle"])["data"]
    took = {e["batch_no"]: abs(e["qty"]) for e in bundle["entries"]}
    left = {c: (erp.doc("Batch", f"{item}-{c}")["data"].get("batch_qty")) for c in ("E1", "E2")}
    t = bill_text(inv["name"])
    rows = bill_rows(t)
    ok = (took == {f"{item}-E1": 1.0, f"{item}-E2": 2.0} and left == {"E1": 0, "E2": 8}
          and len(rows) == 2 and f"{item}-E1" in rows[0] and "01/2027" in rows[0] and f"{item}-E2" in rows[1] and "01/2028" in rows[1])
    check("S2: selling 3 takes 1 from the earlier-expiry batch and 2 from the other; batch quantities agree (0 and 8); the bill prints two lines with batch and MM/YYYY expiry",
          ok, f"took {took} left {left} rows {rows}")


def test_bill_policy_on_every_bill_even_without_stored_terms():
    erp.login()
    inv = erp.doc("Sales Invoice", "ACC-SINV-2026-00023")["data"]       # made before the policy was set up: no terms stored on it
    t = bill_text("ACC-SINV-2026-00023")
    check("bill: the return policy prints on every bill, also on an older sale that has no terms stored (falls back to the POS profile's default terms)", not inv.get("terms") and POLICY_WORDING in t, "terms stored: " + str(bool(inv.get("terms"))))


# ---------- Task 11: branding ----------
BRAND_JSON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "brand.json")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


LOGO_FILE = "assets/logo-main.png"   # the logo + favicon + login splash (user's file main-site-icon_v2.png); the dock/app tile stays the blue Z (tile_logo)


def _png_info(data):
    import struct
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return None
    w, h, depth, ctype = struct.unpack(">IIBB", data[16:26])
    return w, h, depth, ctype   # colour type 6 = RGBA


def test_brand_files():
    if not os.path.exists(BRAND_JSON):
        check("brand.json holds the three values", False, "missing"); return
    b = json.load(open(BRAND_JSON))
    path = os.path.join(ROOT, b.get("logo", ""))
    info = _png_info(open(path, "rb").read()) if os.path.exists(path) else None
    ok = (sorted(b) == ["logo", "name", "tile_logo"] and b["name"] == "Zunkiree ERP" and b["logo"] == LOGO_FILE and b["tile_logo"] == LOGO_FILE and info == (400, 400, 8, 6))
    check("brand.json: name 'Zunkiree ERP'; logo AND tile_logo are assets/logo-main.png (login page, navbar, favicon, splash, apps tile and the top-left rail logo: one valid 400x400 RGBA PNG)", ok, f"{b} {info}")


def test_logo_png_served_and_used_as_favicon():
    erp.login()
    ws = erp.doc("Website Settings", "Website Settings")["data"]
    url = ws.get("app_logo") or ""
    r = urllib.request.urlopen(erp.BASE + url, timeout=30) if url else None
    body = r.read() if r else b""
    ctype = r.headers.get("Content-Type", "") if r else ""
    mine = open(os.path.join(ROOT, LOGO_FILE), "rb").read()
    login = urllib.request.urlopen(erp.BASE + "/login", timeout=30).read().decode("utf-8", "replace")
    import re
    icon = re.search(r'<link[^>]+rel="[^"]*icon[^"]*"[^>]*href="([^"]+)"', login)
    check("the logo is served byte-for-byte as image/png from /files/, Website Settings favicon and Navbar logo are the same URL, and the login page's favicon link points at it",
          body == mine and ctype.startswith("image/png") and ws.get("favicon") == url and bool(icon) and icon.group(1) == url
          and erp.doc("Navbar Settings", "Navbar Settings")["data"].get("app_logo") == url, f"{url} {ctype} {len(body)} icon {icon.group(1) if icon else None}")


def _brand_state():
    ws = erp.doc("Website Settings", "Website Settings")["data"]
    ns = erp.doc("Navbar Settings", "Navbar Settings")["data"]
    sy = erp.doc("System Settings", "System Settings")["data"]
    return ws, ns, sy


def test_brand_settings_applied():
    erp.login()
    b = json.load(open(BRAND_JSON)) if os.path.exists(BRAND_JSON) else {"name": "?"}
    ws, ns, sy = _brand_state()
    logo = ws.get("app_logo")
    ok = (sy.get("app_name") == b["name"] and ws.get("app_name") == b["name"] and bool(logo) and logo.endswith(".png") and ns.get("app_logo") == logo
          and ws.get("favicon") == logo and (ws.get("title_prefix") or "") == b["name"] and "logo-main" in logo
          and ws.get("splash_image") == logo)
    rest = {tuple(e[:3]) for e in ss._load().get("restore", [])}
    kept = all(k in rest for k in (("System Settings", "System Settings", "app_name"), ("Website Settings", "Website Settings", "app_name"),
                                   ("Navbar Settings", "Navbar Settings", "app_logo"), ("Navbar Settings", "Navbar Settings", "help_dropdown"),
                                   ("Website Settings", "Website Settings", "splash_image")))
    check("app name and logo are set in System, Website and Navbar Settings from brand.json (login page, navbar, tab title, favicon); old values are in the manifest", ok and kept,
          f"{sy.get('app_name')} / {ws.get('app_name')} / {logo} / {ns.get('app_logo')}")


def test_help_menu_hidden():
    erp.login()
    ns = erp.doc("Navbar Settings", "Navbar Settings")["data"]
    items = ns.get("help_dropdown", [])
    check("every entry of the Help menu is hidden (7 entries before the branding image; ERPNext's migrate re-synced the list to 3: About, System Health, Frappe Support)", len(items) >= 1 and all(x.get("hidden") for x in items), str([(x["item_label"], x.get("hidden")) for x in items][:7]))


def test_navigation_mode_untouched():
    erp.login()
    check("the user's navigation (Desktop Settings 'Apps' dock mode) is untouched", erp.doc("Desktop Settings", "Desktop Settings")["data"].get("desktop_page") == "Apps")


def test_brand_follows_the_file():
    """Changing brand.json and re-running changes the settings; then the real values are put back."""
    import setup_branding as sb, tempfile
    erp.login()
    real = json.load(open(BRAND_JSON))
    tmp = os.path.join(tempfile.mkdtemp(), "brand.json")
    json.dump({**real, "name": "TEST Other Name"}, open(tmp, "w"))
    try:
        sb.apply(tmp)
        changed = erp.doc("System Settings", "System Settings")["data"].get("app_name") == "TEST Other Name" and erp.doc("Website Settings", "Website Settings")["data"].get("app_name") == "TEST Other Name"
    finally:
        sb.apply(BRAND_JSON)
    back = erp.doc("System Settings", "System Settings")["data"].get("app_name") == real["name"]
    check("changing the name in the brand file and re-running changes the settings; re-running with the real file puts 'Zunkiree ERP' back", changed and back, "")


def test_branding_undo_and_redo():
    import setup_branding as sb, tempfile
    erp.login()
    m = ss._load()
    rest = [e for e in m["restore"] if e[0] in ("System Settings", "Website Settings", "Navbar Settings")]
    files = [e for e in m["created"] if e[0] == "File"]
    tmp = os.path.join(tempfile.mkdtemp(), "m.json")
    json.dump({"created": files, "restore": rest}, open(tmp, "w"))
    try:
        subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "undo_selling.py")], check=True, capture_output=True, env={**os.environ, "SELLING_MANIFEST": tmp})
        ws, ns, sy = _brand_state()
        undone = (sy.get("app_name") == "ERPNext" and ws.get("app_name") == "Frappe" and not ns.get("app_logo") and not ws.get("app_logo")
                  and len(ns.get("help_dropdown", [])) >= 1 and not any(x.get("hidden") for x in ns["help_dropdown"])
                  and not ws.get("splash_image"))
        detail = f"{sy.get('app_name')} / {ws.get('app_name')} / splash {ws.get('splash_image')} / help hidden {[x.get('hidden') for x in ns.get('help_dropdown', [])][:3]}"
    finally:
        for _ in range(6):
            try:
                sb.apply(BRAND_JSON)
                break
            except Exception as e:
                print("branding re-apply failed, retrying:", repr(e)[:80]); time.sleep(8)
    ws, ns, sy = _brand_state()
    again = (sy.get("app_name") == "Zunkiree ERP" and bool(ws.get("app_logo")) and all(x.get("hidden") for x in ns["help_dropdown"])
             and ws.get("splash_image") == ws.get("app_logo"))
    check("undo gives back ERPNext's own names and the Help menu; applying again restores Zunkiree ERP, the logo and the hidden Help menu", undone and again, detail)


def _splash_image_in(html):
    """The src of the first <img> inside the page's splash block (the picture shown while the page loads), or None."""
    import re
    m = re.search(r'class="[^"]*splash[^"]*"', html or "")
    if not m:
        return None
    img = re.search(r'<img[^>]+src="([^"]+)"', html[m.start(): m.start() + 1500])
    return img.group(1) if img else None


def _get_html(path, logged_in):
    if logged_in:
        erp.login()
        req = urllib.request.Request(erp.BASE + path)
        return erp.op.open(req, timeout=30).read().decode("utf-8", "replace")
    return urllib.request.urlopen(erp.BASE + path, timeout=30).read().decode("utf-8", "replace")


def test_login_and_desk_splash_show_the_z():
    erp.login()
    logo = erp.doc("Website Settings", "Website Settings")["data"].get("app_logo")
    login = _get_html("/login", False)
    desk = _get_html("/desk", True)
    out = {}
    for name, html in (("login", login), ("desk", desk)):
        src = _splash_image_in(html)
        out[name] = (src, "erpnext-logo.svg" in html, "frappe-framework-logo.svg" in html)
    zs = all(s and "logo-main" in s and s.endswith(logo.split("/")[-1]) for s, _, _ in out.values())
    ok = zs and not out["login"][1] and not out["login"][2]  # the desk page still carries ERPNext's app list as boot data; the branding app replaces it in the browser (scripts/scan_logo_refs.py lists it)
    check("the picture shown while the login page and the desk load is the new logo (the Website Settings splash image), and the login page source mentions neither erpnext-logo.svg nor frappe-framework-logo.svg",
          ok, str(out))


def test_generated_desktop_icons_are_in_the_manifest():
    erp.login()
    names = [x["name"] for x in erp.get("Desktop Icon", fields=["name"], limit_page_length=2000)["data"]]
    listed = {e[1] for e in ss._load()["created"] if e[0] == "Desktop Icon"}
    check("every Desktop Icon record (36 were generated when the navigation mode was tried, none existed before; migrate later removed the 'Frappe Framework' one) is listed in the manifest so undo can remove them",
          len(names) >= 30 and set(names) <= listed, f"{len(names)} icons, {len(listed)} listed")


def test_desktop_icon_undo_removes_listed_icon():
    """Undo handles Desktop Icon entries: a throw-away icon in a temporary manifest is removed (the real 36 are NOT touched)."""
    import tempfile
    erp.login()
    n = "TEST-Throwaway Icon"
    erp.call("DELETE", "/api/resource/Desktop%20Icon/" + n.replace(" ", "%20"))
    r = erp.create("Desktop Icon", {"label": n, "icon_type": "Link", "link_type": "External", "link": "https://example.com/", "standard": 0, "hidden": 1})
    if "_error" in r:
        check("a Desktop Icon can be made and removed by undo", False, str(r.get("msg", ""))[:120]); return
    name = r["data"]["name"]
    tmp = os.path.join(tempfile.mkdtemp(), "m.json")
    json.dump({"created": [["Desktop Icon", name]]}, open(tmp, "w"))
    subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "undo_selling.py")], check=True, capture_output=True, env={**os.environ, "SELLING_MANIFEST": tmp})
    check("undo removes a listed Desktop Icon record", "_error" in erp.doc("Desktop Icon", name), name)


def test_home_page_has_no_erpnext_onboarding_card():
    erp.login()
    o = erp.doc("Module Onboarding", "Organization Onboarding")["data"]
    rest = [e for e in ss._load()["restore"] if e[:3] == ["Module Onboarding", "Organization Onboarding", "is_complete"]]
    check("the 'Get to know ERPNext' Home card is switched off (onboarding marked complete; the Home workspace itself is standard and untouched; old value kept in the manifest)",
          o.get("is_complete") == 1 and len(rest) == 1 and rest[0][3] == 0, f"complete {o.get('is_complete')}, restore {rest}")


def test_counter_staff_land_on_the_pos():
    """Counter staff land on POS through brand.js (homeFor), not through the Role home page: that page is the same for everyone holding the Sales User role,
    so it also sent an admin or owner who holds that role to POS. The Role home page is therefore empty."""
    erp.login()
    role = erp.doc("Role", "Sales User")["data"]
    js = open(os.path.join(PKG, "public", "js", "brand.js")).read()
    check("the Sales User role has no home page of its own (so owner/admin open on Setup Home); counter staff reach POS through brand.js",
          not role.get("home_page") and "/desk/selling/point-of-sale" in js, f"{role.get('home_page')!r}")


# ---------- Task 9: daily close and open ----------
S9_STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".s9_state.json")
ROUTINE = os.path.join(ROOT, "docs", "pos-daily-routine.md")


def _opening(pos_start):
    r = erp.create("POS Opening Entry", {"company": "Test Pharmacy", "pos_profile": ss.PROFILE, "user": "Administrator", "period_start_date": pos_start,
                                         "balance_details": [{"mode_of_payment": "Cash", "opening_amount": 0}]})
    assert "_error" not in r, r
    s = erp.submit("POS Opening Entry", r["data"]["name"])
    assert "_error" not in s, s
    return r["data"]["name"]


def _close(opening_name):
    """A POS Closing Entry for the session, filled the way the closing form fills it (invoices of the session from the whitelisted get_invoices)."""
    op = erp.doc("POS Opening Entry", opening_name)["data"]
    end = str(datetime.datetime.now())[:19]
    start = op["period_start_date"][:19]
    g = erp.call("GET", "/api/method/erpnext.accounts.doctype.pos_closing_entry.pos_closing_entry.get_invoices",
                 params={"start": start, "end": end, "pos_profile": op["pos_profile"], "user": op["user"]})
    assert "_error" not in g, g
    data = g["message"]
    opening = {x["mode_of_payment"]: x.get("opening_amount") or 0 for x in op["balance_details"]}
    inv = data.get("invoices", [])
    doc = {"pos_opening_entry": opening_name, "period_start_date": start, "period_end_date": end, "pos_profile": op["pos_profile"], "user": op["user"],
           "company": op["company"], "posting_date": str(datetime.date.today()),
           "grand_total": sum(x["grand_total"] for x in inv), "net_total": sum(x["net_total"] for x in inv),
           "total_quantity": sum(x["total_qty"] for x in inv), "total_taxes_and_charges": sum(x["total_taxes_and_charges"] for x in inv),
           "sales_invoices": [{"sales_invoice": x["name"], "posting_date": x["posting_date"], "grand_total": x["grand_total"], "customer": x["customer"],
                               "is_return": x["is_return"], "return_against": x.get("return_against")} for x in inv],
           "payment_reconciliation": [{"mode_of_payment": p["mode_of_payment"], "opening_amount": opening.get(p["mode_of_payment"], 0),
                                       "expected_amount": p["amount"] + opening.get(p["mode_of_payment"], 0), "closing_amount": p["amount"] + opening.get(p["mode_of_payment"], 0)}
                                      for p in data.get("payments", [])] or [{"mode_of_payment": m, "opening_amount": a, "expected_amount": a, "closing_amount": a} for m, a in opening.items()],
           "taxes": [{"account_head": t["account_head"], "amount": t["tax_amount"]} for t in data.get("taxes", [])]}
    c = erp.create("POS Closing Entry", doc)
    assert "_error" not in c, c
    s = erp.submit("POS Closing Entry", c["data"]["name"])
    assert "_error" not in s, s
    return c["data"]["name"]


def s9_fixture():
    """Reproduces the real morning problem once: a session from an earlier day is still open, so a sale made by the POS screen is refused
    ("Outdated POS Opening Entry"); closing it and opening a new session makes selling work again. Submitted documents stay, so the result is kept
    in a small state file. Resumable: an already-open OLD session is used as the outdated one."""
    if os.path.exists(S9_STATE):
        return json.load(open(S9_STATE))
    st = {"closed_current": []}
    today = str(datetime.date.today())
    open_now = erp.get("POS Opening Entry", fields=["name", "period_start_date"], filters=[["pos_profile", "=", ss.PROFILE], ["status", "=", "Open"]])["data"]
    old = [x for x in open_now if x["period_start_date"][:10] < today]
    for x in open_now:
        if x not in old:
            st["closed_current"].append((x["name"], _close(x["name"])))
    st["outdated"] = old[0]["name"] if old else _opening(str(datetime.date.today() - datetime.timedelta(days=1)) + " 09:00:00")
    # a sale made like the POS screen makes it (is_created_using_pos): refused while the old session is open
    body = {"customer": "TEST-Customer", "company": "Test Pharmacy", "is_pos": 1, "is_created_using_pos": 1, "pos_profile": ss.PROFILE, "update_stock": 1,
            "set_warehouse": "Stores - TP", "taxes_and_charges": "Nepal Tax - TP", "remarks": "TEST-S9-blocked2",
            "items": [{"item_code": "TEST-PARA-500", "qty": 1, "rate": 3, "warehouse": "Stores - TP"}], "payments": [{"mode_of_payment": "Cash", "amount": 3}]}
    r = erp.create("Sales Invoice", body)
    st["blocked"] = "_error" in r
    st["blocked_message"] = str(r.get("msg", ""))
    if "_error" not in r:
        s = erp.submit("Sales Invoice", r["data"]["name"])
        st["blocked"] = "_error" in s
        st["blocked_message"] = str(s.get("msg", ""))
        if "_error" in s:
            drop(r["data"]["name"])
        else:
            print("WARNING: the sale was NOT blocked by the outdated session:", r["data"]["name"])
    st["closing_outdated"] = _close(st["outdated"])
    st["new"] = _opening(str(datetime.datetime.now())[:19])
    n2 = bill_draft(3, customer="TEST-Customer", remarks="TEST-S9-sale2", via_pos=True)
    s2 = erp.submit("Sales Invoice", n2)
    st["sale"] = n2 if "_error" not in s2 else None
    st["sale_error"] = str(s2.get("msg", ""))[:200] if "_error" in s2 else ""
    json.dump(st, open(S9_STATE, "w"))
    return st


def test_old_session_blocks_and_new_session_works():
    erp.login()
    st = s9_fixture()
    out = erp.doc("POS Opening Entry", st["outdated"])["data"]
    clo = erp.doc("POS Closing Entry", st["closing_outdated"])["data"]
    sale = erp.doc("Sales Invoice", st["sale"])["data"] if st.get("sale") else {}
    new_day = erp.doc("POS Opening Entry", st["new"])["data"]["period_start_date"][:10]   # the fixture is made once: its sale is dated the day the NEW session was opened, not necessarily today
    ok = (st["blocked"] and ("outdated" in st["blocked_message"].lower()) and out["status"] == "Closed" and out["period_start_date"][:10] < str(datetime.date.today())
          and clo["docstatus"] == 1 and sale.get("docstatus") == 1 and sale.get("posting_date") == new_day)
    check("an old open session refuses a sale ('Outdated POS Opening Entry'); closing it (POS Closing Entry) and opening a new session makes a sale work", ok,
          f"{st['blocked_message'][:60]} | old {out['status']} | sale {sale.get('name')} {st.get('sale_error', '')}")


def test_exactly_one_open_session():
    erp.login()
    op = erp.get("POS Opening Entry", fields=["name", "period_start_date"], filters=[["pos_profile", "=", ss.PROFILE], ["status", "=", "Open"]])["data"]
    if op and op[0]["period_start_date"][:10] < str(datetime.date.today()):
        print(f"WARNING: the open POS session {op[0]['name']} is from {op[0]['period_start_date'][:10]}: close it and open a new one (docs/pos-daily-routine.md) or sales are refused.")
    check("exactly one POS session is open for the counter profile (more than one, or none, stops sales)", len(op) == 1, str([x["name"] for x in op]))


def test_closing_entry_shortcut_in_selling_sidebar():
    erp.login()
    rows = erp.get("Custom Sidebar", fields=["name", "module", "user"], filters=[["module", "=", "Selling"]])["data"]
    items = []
    for r in rows:
        d = erp.doc("Custom Sidebar", r["name"])["data"]
        items += [(i.get("link_type"), i.get("link_to")) for i in d["sidebar_items"]]
    check("the Selling sidebar offers POS Opening Entry and POS Closing Entry (a Custom Sidebar layer; the standard sidebar is not edited)",
          ("DocType", "POS Opening Entry") in items and ("DocType", "POS Closing Entry") in items, str(items))


def test_daily_routine_document():
    txt = open(ROUTINE, encoding="utf-8").read() if os.path.exists(ROUTINE) else ""
    need = ["Morning", "Night", "POS Opening Entry", "POS Closing Entry", "Outdated POS Opening Entry", "Complete Order", "Walk-in"]
    miss = [n for n in need if n not in txt]
    check("docs/pos-daily-routine.md exists in plain words and names the morning open, the night close and the 'Outdated POS Opening Entry' message", not miss and len(txt) > 600, f"missing {miss}")


# ---------- Task 10: reports ----------
def run_report(name):
    """Rows of a Query Report as dicts (keys = the report's column fieldnames), or None when the report cannot run."""
    r = erp.call("GET", "/api/method/frappe.desk.query_report.run", params={"report_name": name, "filters": {}})
    if "_error" in r:
        return None
    cols = [c["fieldname"] if isinstance(c, dict) else str(c).split(":")[0] for c in r["message"]["columns"]]
    return [dict(zip(cols, row)) if isinstance(row, (list, tuple)) else row for row in r["message"]["result"]]


def test_reports_exist_with_roles():
    erp.login()
    ok, detail = True, {}
    for n in ss.REPORTS:
        d = erp.doc("Report", n).get("data") or {}
        roles = {x["role"] for x in d.get("roles", [])}
        detail[n] = (d.get("report_type"), sorted(roles)[:2])
        ok = ok and d.get("report_type") == "Query Report" and {"Sales Manager", "System Manager"} <= roles
    check("the four reports exist as Query Reports and Sales Manager and System Manager may open them", ok, str(detail)[:200])


def test_report_medicines_without_price():
    erp.login()
    for n in ("TEST-NOPRICE", "TEST-ZEROPRICE"):
        if not erp.doc("Item", n).get("data"):
            r = erp.create("Item", {"item_code": n, "item_name": n + " 10 mg", "item_group": "Medicine", "stock_uom": "Nos", "is_stock_item": 1})
            assert "_error" not in r, r
    if not _prices(["TEST-ZEROPRICE"]):
        r = erp.create("Item Price", {"item_code": "TEST-ZEROPRICE", "price_list": "Standard Selling", "price_list_rate": 0, "selling": 1, "currency": "NPR"})
        assert "_error" not in r, r
        ss.manifest_add("Item Price", r["data"]["name"])
    rows = run_report(ss.REPORTS[0])
    got = {x["item_code"] for x in rows} if rows is not None else None
    ok = got is not None and {"TEST-NOPRICE", "TEST-ZEROPRICE"} <= got and not ({"TEST-MRP-UP", "TEST-PARA-500", "TEST-MRP-DOWN"} & got)
    check("report 'Medicines with no selling price': a medicine with no price and one with price 0 are listed; medicines that have a price are not", ok, str(sorted(got)[:8]) if got else "no result")


def test_report_mrp_drift():
    erp.login()
    mrp_fixtures()
    _set_price("TEST-MRP-DOWN", 5)
    before = {x["item_code"] for x in (run_report(ss.REPORTS[1]) or [])}
    _set_price("TEST-MRP-DOWN", 6)
    try:
        rows = run_report(ss.REPORTS[1]) or []
    finally:
        _set_price("TEST-MRP-DOWN", 5)
    mine = [x for x in rows if x["item_code"] == "TEST-MRP-DOWN"]
    ok = ("TEST-MRP-DOWN" not in before and len(mine) == 1 and mine[0]["newest_receipt_mrp"] == 5 and mine[0]["selling_price"] == 6
          and not {"TEST-MRP-UP", "TEST-MRP-OLD"} & {x["item_code"] for x in rows})
    check("report 'MRP drift': a price that differs from the newest receipt MRP is listed (price 6 vs MRP 5), and not when they agree (price 5)", ok, str(mine)[:160])


def test_report_older_batch_dearer():
    erp.login()
    mrp_fixtures()
    _set_price("TEST-MRP-DOWN", 5)
    rows = run_report(ss.REPORTS[2]) or []
    mine = [x for x in rows if x["item_code"] == "TEST-MRP-DOWN"]
    ok = (len(mine) == 1 and mine[0]["batch"] == "TEST-MRP-DOWN-B1" and mine[0]["batch_mrp"] == 7 and mine[0]["selling_price"] == 5 and mine[0]["qty_left"] == 10
          and not {x["item_code"] for x in rows} & {"TEST-MRP-UP", "TEST-MRP-OLD", "TEST-MRP-HAND"})
    w = [x for x in ss.mrp_warnings() if x[0] == "TEST-MRP-DOWN"]
    check("report 'MRP mismatch': the older batch still in stock with a higher MRP than the price is listed (TEST-MRP-DOWN-B1: MRP 7, price 5, 10 left); agrees with mrp_warnings()",
          ok and len(w) == 1 and w[0][1] == "TEST-MRP-DOWN-B1", str(mine)[:160])


def test_report_credit_bill_without_phone():
    erp.login()
    ex = erp.get("Sales Invoice", fields=["name"], filters=[["remarks", "=", "TEST-NoPhone-credit"], ["docstatus", "=", 1]])["data"]
    if not ex:   # made by API, which skips the browser-only phone rule: exactly the gap this report watches
        r = seller_draft("TEST-No Phone", 3, "TEST-NoPhone-credit")
        assert "_error" not in r, r
        s = seller_submit(r["data"]["name"])
        assert "_error" not in s, s
        ex = [{"name": r["data"]["name"]}]
    rows = run_report(ss.REPORTS[3]) or []
    names = {x["sales_invoice"] for x in rows}
    ok = ex[0]["name"] in names and "ACC-SINV-2026-00010" not in names
    check("report 'Credit bills, customer has no phone': an unpaid bill for a customer without a phone (made by API) is listed; the credit bill of a customer WITH a phone is not", ok, f"{len(rows)} rows")


def bill_pdf(name):
    """The bill as a PDF made by wkhtmltopdf INSIDE the backend container from the bill's own HTML (it has no outside files). ERPNext's own
    'Get PDF' is not used: it fails here (Chromium will not start; wkhtmltopdf cannot reach the site address)."""
    html = "<html><head><meta charset='utf-8'></head><body>" + render(name, BILL) + "</body></html>"
    r = subprocess.run(["docker", "exec", "-i", "pharma-erp-backend-1", "wkhtmltopdf", "--quiet", "--page-size", "A4", "-", "-"], input=html.encode("utf-8"), capture_output=True, timeout=180)
    return r.stdout if r.stdout[:4] == b"%PDF" else b"ERROR " + r.stderr[:200]


def pdf_pages(data):
    import re
    return len(re.findall(rb"/Type\s*/Page[^s]", data))


def test_bill_pdf_and_page_breaks():
    """A 12-item bill fits one A4 page and a long bill continues on more pages (rows and the totals block are marked not to split)."""
    erp.login()
    a = bill_draft(5, rows=12)
    b = bill_draft(5, rows=45)
    try:
        p12, p45 = bill_pdf(a), bill_pdf(b)
    finally:
        drop(a); drop(b)
    ok = p12[:4] == b"%PDF" and p45[:4] == b"%PDF" and pdf_pages(p12) == 1 and pdf_pages(p45) >= 2
    if p12[:4] == b"%PDF":
        open(_sample_path("sample-bill-12-items.pdf"), "wb").write(p12)
    check("bill as PDF (A4, wkhtmltopdf from the bill's own HTML): a 12-item bill is one page, a 45-item bill runs on to more pages", ok,
          f"12 items: {pdf_pages(p12) if p12[:4] == b'%PDF' else p12[:80]} page(s); 45 items: {pdf_pages(p45) if p45[:4] == b'%PDF' else p45[:80]} page(s)")


# ---------- Task 12: spec 12 gaps found by the self-review ----------
def test_sale_lowers_stock_once():
    """Anti-goal: a sale that lowers stock twice. The S2 sale of 3 units (two batches) has exactly one stock ledger line per batch, 3 units out in total."""
    erp.login()
    inv = erp.get("Sales Invoice", fields=["name"], filters=[["remarks", "=", "TEST-S2-sale"], ["docstatus", "=", 1]])["data"]
    if not inv:
        check("stock goes down once per sale", False, "S2 sale missing (run the S2 test first)"); return
    sle = erp.get("Stock Ledger Entry", fields=["actual_qty", "batch_no", "serial_and_batch_bundle"], filters=[["voucher_type", "=", "Sales Invoice"], ["voucher_no", "=", inv[0]["name"]], ["is_cancelled", "=", 0]])["data"]
    check("a sale lowers stock once: one stock ledger line (bundle of 2 batches), 3 units out in total, no second posting", len(sle) == 1 and sle[0]["actual_qty"] == -3, str(sle))


def test_credit_part_paid_and_bypass():
    """Spec 12: a part-paid credit sale is saved (status Partly Paid); a Credit Manager may go over the limit, a plain seller may not. Made once."""
    erp.login()
    part = erp.get("Sales Invoice", fields=["name", "status", "outstanding_amount"], filters=[["remarks", "=", "TEST-S3-part-paid"], ["docstatus", "=", 1]])["data"]
    if not part:
        r = seller_draft("TEST-Credit Co", 100, "TEST-S3-part-paid", paid=40)
        assert "_error" not in r, r
        s = seller_submit(r["data"]["name"])
        assert "_error" not in s, s
        part = [erp.doc("Sales Invoice", r["data"]["name"])["data"]]
    p = erp.doc("Sales Invoice", part[0]["name"])["data"]
    check("a part-paid credit sale (100, 40 paid) is saved as Partly Paid with 60 owed", p["status"] == "Partly Paid" and p["outstanding_amount"] == 60, f"{p['status']} {p['outstanding_amount']}")
    by = erp.get("Sales Invoice", fields=["name"], filters=[["remarks", "=", "TEST-S3-bypass"], ["docstatus", "=", 1]])["data"]
    base = [r["role"] for r in erp.doc("User", SELLER)["data"]["roles"] if r["role"] != CM]
    if not by:
        r = seller_draft("TEST-Credit Co", 600, "TEST-S3-bypass")      # 600 over a limit of 500: refused for a plain seller (see test_credit_blocked_over_limit)
        assert "_error" not in r, r
        try:
            erp.update("User", SELLER, {"roles": [{"role": x} for x in base + [CM]]})
            s = seller_submit(r["data"]["name"])
        finally:
            erp.update("User", SELLER, {"roles": [{"role": x} for x in base]})
        if "_error" in s:
            drop(r["data"]["name"])
            check("a Credit Manager may submit a sale over the limit", False, str(s.get("msg", ""))[:140]); return
        pe = erp.call("GET", "/api/method/erpnext.accounts.doctype.payment_entry.payment_entry.get_payment_entry", params={"dt": "Sales Invoice", "dn": r["data"]["name"]})["message"]
        pe.update({"mode_of_payment": "Cash", "reference_no": "TEST-S3-bypass", "reference_date": str(datetime.date.today())})
        c = erp.create("Payment Entry", pe)
        if "_error" not in c:
            erp.submit("Payment Entry", c["data"]["name"])
        by = [{"name": r["data"]["name"]}]
    b = erp.doc("Sales Invoice", by[0]["name"])["data"]
    roles_after = [r["role"] for r in erp.doc("User", SELLER)["data"]["roles"]]
    check("a user with the Credit Manager role may submit a sale over the limit (600 against 500); the role was removed again and the sale paid off", b["docstatus"] == 1 and b["grand_total"] == 600 and CM not in roles_after, f"{b['status']} {roles_after}")


# ---------- Task 13: branding app and image (build only; nothing on the running site) ----------
IMAGE = "zunkiree/pharma:v16.61.0-14"
APP_DIR = os.path.join(ROOT, "branding_app", "zunkiree_pharma")
PKG = os.path.join(APP_DIR, "zunkiree_pharma")


def in_image(script, timeout=180):
    """Runs a shell command in a THROWAWAY container of the new image: no network, no volumes, not part of the live stack."""
    r = subprocess.run(["docker", "run", "--rm", "--network", "none", "--entrypoint", "bash", IMAGE, "-c", script], capture_output=True, text=True, timeout=timeout)
    return r.returncode, r.stdout, r.stderr


def test_image_carries_the_new_logo():
    import hashlib
    want = hashlib.sha256(open(os.path.join(ROOT, LOGO_FILE), "rb").read()).hexdigest()
    rc, out, err = in_image("cd /home/frappe/frappe-bench/apps/zunkiree_pharma/zunkiree_pharma && sha256sum public/images/logo-main.png && ls public/images && grep -c '\"logo\": \"assets/logo-main.png\", \"tile_logo\": \"assets/logo-main.png\"' brand.json && grep -c 'v=10' hooks.py")
    check("the image carries the new logo file once (public/images/logo-main.png has the same checksum and is the only image), brand.json names it for logo and tile_logo, the asset version stamp is ?v=10",
          rc == 0 and want in out and "logo-z-blue" not in out and "logo.svg" not in out and "logo.png" not in out and out.strip().endswith("2"), (err or out)[-160:])


def test_tile_logo_svg_and_value():
    b = json.load(open(BRAND_JSON)) if os.path.exists(BRAND_JSON) else {}
    path = os.path.join(ROOT, b.get("tile_logo", ""))
    data = open(path, "rb").read() if b.get("tile_logo") and os.path.exists(path) else b""
    same = data == open(os.path.join(ROOT, LOGO_FILE), "rb").read()
    check("tile logo (apps tile and top-left rail logo): scripts/brand.json tile_logo is the same valid 400x400 RGBA PNG as the logo (the user's new icon; the old blue Z is no longer used)",
          bool(b.get("tile_logo")) and _png_info(data) == (400, 400, 8, 6) and same, f"{b.get('tile_logo')} {_png_info(data)}")


def test_app_files_and_baked_brand():
    need = ["pyproject.toml", "zunkiree_pharma/__init__.py", "zunkiree_pharma/hooks.py", "zunkiree_pharma/api.py", "zunkiree_pharma/modules.txt", "zunkiree_pharma/patches.txt",
            "zunkiree_pharma/zunkiree_pharma/__init__.py", "zunkiree_pharma/public/css/brand.css", "zunkiree_pharma/public/js/brand.js",
            "zunkiree_pharma/public/images/logo-main.png", "zunkiree_pharma/brand.json"]
    miss = [n for n in need if not os.path.exists(os.path.join(APP_DIR, n))]
    same = (not miss) and json.load(open(os.path.join(PKG, "brand.json"))) == json.load(open(BRAND_JSON)) and \
        open(os.path.join(PKG, "public", "images", "logo-main.png"), "rb").read() == open(os.path.join(ROOT, json.load(open(BRAND_JSON))["logo"]), "rb").read() \
        and sorted(os.listdir(os.path.join(PKG, "public", "images"))) == ["logo-main.png"]
    check("the branding app has all its files and its baked brand.json and logo are exactly the ones in scripts/ and assets/ (single source; the new logo is the only image)", not miss and same, f"missing {miss}")


def test_rail_logo_css_js_use_the_tile_logo():
    css = open(os.path.join(PKG, "public", "css", "brand.css")).read() if os.path.exists(os.path.join(PKG, "public", "css", "brand.css")) else ""
    js = open(os.path.join(PKG, "public", "js", "brand.js")).read() if os.path.exists(os.path.join(PKG, "public", "js", "brand.js")) else ""
    hooks = open(os.path.join(PKG, "hooks.py")).read() if os.path.exists(os.path.join(PKG, "hooks.py")) else ""
    ok = ("logo-main.png" in css and "logo-z-blue" not in css and "erpnext-logo" in css and "tile_logo" in js and "app_include_css" in hooks and "app_include_js" in hooks and "extend_bootinfo" in hooks)
    check("the rail-logo CSS replaces the ERPNext logo image with logo-main.png, the JS reads tile_logo from the boot data, and the hooks load both and extend the boot data", ok, "")


def test_get_apps_filter():
    """Unit test inside a throwaway container of the new image: only our entry is returned, titled and logo'd from the brand file; other apps are hidden on the apps screen."""
    prog = r"""
import json, zunkiree_pharma.api as a
apps = [{"name": "erpnext", "logo": "/assets/erpnext/images/erpnext-logo.svg", "title": "ERPNext", "route": "/desk/home"},
        {"name": "frappe", "logo": "/assets/frappe/images/frappe-framework-logo.svg", "title": "Framework", "route": "/desk/build"},
        {"name": "other", "logo": "/x.svg", "title": "Other", "route": "/o"}]
ours = a.filter_apps(apps)
app_data = [{"app_name": "frappe", "app_title": "Framework", "on_apps_screen": True, "app_logo_url": "/assets/frappe/images/frappe-framework-logo.svg", "dock": [1]},
            {"app_name": "erpnext", "app_title": "ERPNext", "on_apps_screen": True, "app_logo_url": "/assets/erpnext/images/erpnext-logo.svg", "app_route": "/desk/home", "dock": [2]},
            {"app_name": "other", "app_title": "Other", "on_apps_screen": True, "app_logo_url": "/x.svg", "dock": []}]
re = a.rebrand_app_data(app_data)
print(json.dumps({"ours": ours, "re": re}))
"""
    rc, out, err = in_image("cd /home/frappe/frappe-bench && env/bin/python - <<'PY'\n" + prog + "\nPY")
    try:
        d = json.loads(out.strip().splitlines()[-1])
        brand = json.load(open(BRAND_JSON))
        o = d["ours"]
        re = {x["app_name"]: x for x in d["re"]}
        ok = (len(o) == 1 and o[0]["name"] == "erpnext" and o[0]["title"] == brand["name"] and o[0]["logo"].endswith("/images/logo-main.png") and o[0]["route"] == "/desk/home"
              and re["erpnext"]["app_title"] == brand["name"] and re["erpnext"]["app_logo_url"].endswith("/images/logo-main.png") and re["erpnext"]["on_apps_screen"] is True
              and re["erpnext"]["dock"] == [2] and re["frappe"]["on_apps_screen"] is False and re["frappe"]["dock"] == [1] and re["other"]["on_apps_screen"] is False)
        detail = str(o)[:120]
    except Exception as e:
        ok, detail = False, f"rc {rc} {err[-150:] or out[-150:]} {e}"
    check("app logic (throwaway container): get_apps returns only our entry (name, tile logo, route); the boot data keeps the ERPNext dock but is retitled with the Z logo, and the Framework and other apps leave the apps screen", ok, detail)


def test_branding_image_built():
    r = subprocess.run(["docker", "image", "inspect", IMAGE, "--format", "{{.Size}}"], capture_output=True, text=True)
    if r.returncode:
        check("branding image zunkiree/pharma:v16.61.0-1 exists and holds the app", False, "image not built"); return
    rc, out, err = in_image("cd /home/frappe/frappe-bench && cat sites/apps.txt && ls apps && env/bin/python -c 'import zunkiree_pharma, frappe; print(\"APP-OK\", zunkiree_pharma.__version__)' && ls assets/zunkiree_pharma/images assets/zunkiree_pharma/css assets/zunkiree_pharma/js")
    ok = rc == 0 and "zunkiree_pharma" in out and "APP-OK" in out and "logo-main.png" in out and "brand.css" in out and "brand.js" in out
    check("branding image exists; inside it the app is installed in the Python environment, listed in apps.txt, and its built assets (logo, css, js) are in assets", ok, f"{int(r.stdout.strip() or 0) / 1e9:.2f} GB; {err[-120:]}")


def test_branding_override_file_valid():
    ov = os.path.join(ROOT, "frappe_docker", "branding-app.override.yml")
    if not os.path.exists(ov):
        check("branding-app.override.yml is valid and every Frappe service uses the new image", False, "missing"); return
    fd = os.path.join(ROOT, "frappe_docker")
    r = subprocess.run(["docker", "compose", "--env-file", pp.ENVFILE, "-p", "pharma-erp", "-f", os.path.join(fd, "pwd.yml"), "-f", os.path.join(fd, "pos-patch.override.yml"), "-f", ov, "config", "--format", "json"],
                       capture_output=True, text=True)
    if r.returncode:
        check("branding-app.override.yml is valid and every Frappe service uses the new image", False, r.stderr[-200:]); return
    cfg = json.loads(r.stdout)["services"]
    frappe = ["backend", "configurator", "create-site", "frontend", "queue-long", "queue-short", "scheduler", "websocket"]
    ok = all(cfg[s]["image"] == IMAGE for s in frappe) and cfg["db"]["image"].startswith("mariadb") and all(cfg[s]["image"].startswith("redis") for s in ("redis-cache", "redis-queue"))
    pos = any("point-of-sale.bundle.patched.js" in str(m) for m in cfg["backend"].get("volumes", [])) and any("point-of-sale.bundle.patched.js" in str(m) for m in cfg["frontend"].get("volumes", []))
    check("docker compose config with pwd.yml + POS patch override + branding override is valid: the 8 Frappe services use the new image, db and redis are unchanged, the POS patch mount is still there (outside the image)", ok and pos, str({s: cfg[s]["image"] for s in frappe})[:160])


def test_pdf_path_in_image():
    """Get PDF fix baked into the image: Frappe's own lookup finds a working Chromium launcher, Chromium prints a PDF, and the font is monospace (Liberation Mono for Courier)."""
    html = "<html><head><meta charset='utf-8'></head><body style='font-family:\"Courier New\",Courier,monospace'><h3>Zunkiree bill 12345</h3><p>TEST Paracetamol 500mg  1  5.00  5.00</p></body></html>"
    script = ("cd /home/frappe/frappe-bench && mkdir -p sites/frontend && echo '{}' > sites/frontend/site_config.json && "
              "env/bin/python -c \"import frappe; frappe.init(site='frontend', sites_path='sites'); from frappe.utils.print_utils import find_or_download_chromium_executable as f; print('FRAPPE-PICKS', f())\" && "
              "fc-match 'Courier New' && "
              "cat > /tmp/b.html <<'EOF'\n" + html + "\nEOF\n"
              "chromium/chrome-linux/headless_shell --no-sandbox --disable-gpu --print-to-pdf=/tmp/b.pdf file:///tmp/b.html >/dev/null 2>&1; "
              "ls -la /tmp/b.pdf | awk '{print \"PDF-BYTES\", $5}'; grep -a -o 'LiberationMono[A-Za-z-]*' /tmp/b.pdf | head -1")
    rc, out, err = in_image(script)
    ok = ("FRAPPE-PICKS /home/frappe/frappe-bench/chromium/chrome-linux/headless_shell" in out and "Liberation Mono" in out and "PDF-BYTES" in out and "LiberationMono" in out)
    check("Get PDF path in the image: Frappe's lookup picks the baked headless_shell launcher (no download), Chromium prints a PDF, 'Courier New' maps to Liberation Mono and is embedded", ok, (out.strip().replace("\n", " | ") + err[-100:])[:200])


def test_pos_bundle_unchanged_in_image():
    """The POS patch is mounted over ERPNext's POS file by name. The image build must not change that file (name or content), or the patch would no longer fit."""
    import hashlib
    orig = hashlib.md5(open(pp.ORIGINAL, "rb").read()).hexdigest()
    rc, out, err = in_image("cd /home/frappe/frappe-bench && grep -o 'point-of-sale.bundle.[A-Z0-9]*.js' assets/assets.json | head -1 && md5sum apps/erpnext/erpnext/public/dist/js/point-of-sale.bundle.PFZVMG5J.js")
    check("the new image has the same POS bundle (point-of-sale.bundle.PFZVMG5J.js, same checksum as the saved original), so the POS patch mount still fits", rc == 0 and "PFZVMG5J" in out and orig in out, (out + err[-80:]).strip().replace("\n", " | ")[:200])


def test_frappe_chrome_generator_starts_in_image():
    """Frappe's OWN PDF generator starts its Chromium in the new image (on the current live image the same steps end in 'Chromium took too long to start')."""
    prog = ('import frappe\\nfrappe.init(site="frontend", sites_path="sites")\\nfrappe.local.site = "frontend"\\n'
            'from frappe.utils.pdf_generator.chrome_pdf_generator import ChromePDFGenerator\\ng = ChromePDFGenerator()\\n'
            'try:\\n    g._initialize_chromium(); g.start_chromium_process(); g._set_devtools_url()\\n    print("DEVTOOLS-OK", (g._devtools_url or "")[:5])\\n'
            'except Exception as e:\\n    print("FAILED", type(e).__name__, e)\\nfinally:\\n    g._stop_chromium_process()\\n')
    rc, out, err = in_image("cd /home/frappe/frappe-bench && mkdir -p sites/frontend && echo '{}' > sites/frontend/site_config.json && timeout 90 env/bin/python -c \"$(printf '" + prog + "')\" 2>&1 | tail -3")
    check("Frappe's own PDF generator starts Chromium in the new image (DevTools reached; no 'took too long to start')", "DEVTOOLS-OK ws://" in out, out.strip().replace("\n", " | ")[:160])


def test_real_bill_pdf_from_new_image():
    """The real 'Zunkiree Bill' of a saved invoice, printed to PDF by the NEW image's Chromium on a throwaway container: one A4 page, Liberation Mono embedded."""
    erp.login()
    html = "<html><head><meta charset='utf-8'></head><body>" + render("ACC-SINV-2026-00023", BILL) + "</body></html>"
    r = subprocess.run(["docker", "run", "-i", "--rm", "--network", "none", "--entrypoint", "bash", IMAGE, "-c",
                        "cd /home/frappe/frappe-bench && cat > /tmp/b.html && chromium/chrome-linux/headless_shell --no-sandbox --disable-gpu --no-pdf-header-footer --print-to-pdf=/tmp/b.pdf file:///tmp/b.html >/dev/null 2>&1; cat /tmp/b.pdf"],
                       input=html.encode("utf-8"), capture_output=True, timeout=180)
    data = r.stdout
    ok = data[:4] == b"%PDF" and pdf_pages(data) == 1 and b"LiberationMono" in data and b"2083/08/17" in html.encode()
    if data[:4] == b"%PDF":
        open(_sample_path("sample-bill-chromium.pdf"), "wb").write(data)
    check("the real Zunkiree Bill (ACC-SINV-2026-00023) printed to PDF by the new image's Chromium: one A4 page, monospace Liberation Mono embedded", ok, f"{len(data)} bytes, {pdf_pages(data) if data[:4] == b'%PDF' else 'no pdf'} page(s), mono {b'LiberationMono' in data}")


# ---------- Task 14: the branding app on the live site ----------
def _get_apps_as(user=None):
    if user:
        with as_user(user):
            return erp.call("GET", "/api/method/frappe.apps.get_apps").get("message")
    return erp.call("GET", "/api/method/frappe.apps.get_apps").get("message")


def test_apps_screen_only_ours():
    erp.login()
    brand = json.load(open(BRAND_JSON))
    res = {"Administrator": _get_apps_as(), "test-shopadmin": _get_apps_as("test-shopadmin@example.com")}
    ok = all(isinstance(r, list) and len(r) == 1 and r[0]["name"] == "erpnext" and r[0]["title"] == brand["name"] and r[0]["logo"].endswith("/images/logo-main.png")
             and r[0]["route"] == "/desk/home" for r in res.values())
    check("apps screen data: for Administrator and for a shop user the API returns exactly one app, titled 'Zunkiree ERP' with the Z logo (no ERPNext, no Framework)", ok,
          str({k: [(x["name"], x["title"]) for x in v] if isinstance(v, list) else v for k, v in res.items()})[:200])


def test_brand_values_from_file():
    import urllib.request
    b = json.load(open(BRAND_JSON))
    svg = open(os.path.join(ROOT, b["tile_logo"]), "rb").read()
    got = {}
    for path in ("/assets/zunkiree_pharma/images/logo-main.png", "/assets/zunkiree_pharma/css/brand.css", "/assets/zunkiree_pharma/js/brand.js"):
        try:
            got[path] = urllib.request.urlopen(erp.BASE + path, timeout=20).read()
        except Exception as e:
            got[path] = repr(e).encode()
    ok = got["/assets/zunkiree_pharma/images/logo-main.png"] == svg and b"erpnext-logo" in got["/assets/zunkiree_pharma/css/brand.css"] and b"zunkiree_brand" in got["/assets/zunkiree_pharma/js/brand.js"]
    check("the web server serves the app's logo (byte-identical to assets/logo-main.png), brand.css and brand.js", ok, str({k.split('/')[-1]: len(x) for k, x in got.items()}))


def test_get_pdf_live():
    erp.login()
    url = erp.BASE + "/api/method/frappe.utils.print_format.download_pdf?doctype=Sales%20Invoice&name=ACC-SINV-2026-00023&format=Zunkiree%20Bill&no_letterhead=1"
    import urllib.error
    try:
        data = erp.op.open(url, timeout=180).read()
    except urllib.error.HTTPError as e:
        data = b"ERROR " + e.read()[:160]
    check("Get PDF works on the live site: the Zunkiree Bill of ACC-SINV-2026-00023 comes back as a one-page PDF", data[:4] == b"%PDF" and pdf_pages(data) == 1, f"{len(data)} bytes {data[:60] if data[:4] != b'%PDF' else ''}")


def test_rollback_compose_uses_original_image():
    """The rollback file set (pwd.yml + POS patch only) points all 8 Frappe services at the ORIGINAL image and keeps the POS patch mount."""
    fd = os.path.join(ROOT, "frappe_docker")
    r = subprocess.run(["docker", "compose", "--env-file", pp.ENVFILE, "-p", "pharma-erp", "-f", os.path.join(fd, "pwd.yml"), "-f", os.path.join(fd, "pos-patch.override.yml"), "config", "--format", "json"], capture_output=True, text=True)
    if r.returncode:
        check("rollback compose set is valid and uses the original image", False, r.stderr[-160:]); return
    cfg = json.loads(r.stdout)["services"]
    frappe = ["backend", "configurator", "create-site", "frontend", "queue-long", "queue-short", "scheduler", "websocket"]
    ok = all(cfg[s]["image"] == "frappe/erpnext:v16.61.0" for s in frappe) and any("point-of-sale.bundle.patched.js" in str(m) for m in cfg["backend"].get("volumes", []))
    img = subprocess.run(["docker", "image", "inspect", "frappe/erpnext:v16.61.0", "--format", "{{.Id}}"], capture_output=True, text=True).returncode == 0
    check("rollback compose set (pwd.yml + POS patch override) uses the original ERPNext image for all 8 Frappe services, keeps the POS patch mount, and that image is still in Docker", ok and img, "")


def test_tile_label_css_lets_the_name_wrap():
    css = open(os.path.join(PKG, "public", "css", "brand.css")).read()
    import re
    rule = re.search(r"body\.desktop-page\s+\.desktop-icon\s+\.icon-title\s*\{([^}]*)\}", css)
    ok = bool(rule) and "white-space: normal !important" in rule.group(1) and "text-overflow: clip !important" in rule.group(1)
    check("brand.css lets the apps-screen tile name wrap onto two lines instead of 'Zunkiree Ph...' (rule 'body.desktop-page .desktop-icon .icon-title', stronger than the page's own; ships with the next image rebuild)", ok, "")


def test_no_onboarding_cards_or_tutorial_videos():
    """The client must not see ERPNext's onboarding cards or its tutorial videos (YouTube links, ERPNext trainer, ERPNext logo)."""
    erp.login()
    mo = erp.get("Module Onboarding", fields=["name", "is_complete"], limit_page_length=100)["data"]
    steps = erp.get("Onboarding Step", fields=["name", "video_url", "intro_video_url"], limit_page_length=500)["data"]
    with_video = [s["name"] for s in steps if s.get("video_url") or s.get("intro_video_url")]
    rest = {tuple(e[:3]) for e in ss._load()["restore"]}
    kept = all(("Module Onboarding", m["name"], "is_complete") in rest for m in mo if m["name"] != "Organization Onboarding") and len(mo) >= 9
    check("all onboarding cards are switched off (9 Module Onboardings complete) and none of the 69 onboarding steps still has a video link; old values are in the manifest",
          bool(mo) and all(m["is_complete"] for m in mo) and not with_video and kept, f"{sum(1 for m in mo if not m['is_complete'])} cards still on, {len(with_video)} steps with a video")


def test_no_tutorial_widgets_on_screens():
    """Browser scan (opt-in: BROWSER_SCAN=1, about 2 minutes): no onboarding card, tutorial video, iframe, ERPNext logo image or 'Watch video'/'Learn more'/'Frappe School' text on the main screens and module pages."""
    if os.environ.get("BROWSER_SCAN") != "1":
        print("SKIP browser scan of the main screens (set BROWSER_SCAN=1; it opens a browser for about 2 minutes)")
        return
    import scan_screens
    res = scan_screens.scan()
    bad = {k: x for k, x in res.items() if x.get("hits") or x.get("media") or x.get("notfound") or x.get("error")}
    check(f"browser scan of {len(res)} screens (Home, all module pages, POS, lists): no onboarding card, tutorial video, iframe or ERPNext logo image", len(res) >= 15 and not bad, str(bad)[:200])


def test_flow_hidden_from_the_navigation_bar():
    """The unused 'Flow' button is hidden for everyone through the site's layer of the Frappe dock; the other dock items are untouched."""
    erp.login()
    layer = erp.get("Dock", fields=["name"], filters=[["app", "=", "frappe"], ["standard", "=", 0], ["user", "=", ""]])["data"]
    rows = erp.doc("Dock", layer[0]["name"])["data"]["items"] if layer else []
    base = erp.doc("Dock", "frappe")["data"]["items"]
    er = erp.doc("Dock", "erpnext")["data"]["items"]
    listed = {e[1] for e in ss._load()["created"] if e[0] == "Dock"}
    same = [(i["link_to"]) for i in rows] == [i["link_to"] for i in base] and len(rows) >= 14
    only_flow = [i["link_to"] for i in rows if i.get("hidden")] == ["Flow"]
    base_untouched = all(not i.get("hidden") for i in base)
    erp_ok = [(i.get("link_to"), i.get("hidden") or 0) for i in er][:9] == [(n, 0) for n in ("Setup", "Accounts", "Selling", "Buying", "Stock", "Manufacturing", "Projects", "Assets", "Quality")]
    check("'Flow' is hidden for everyone by the site layer of the Frappe dock (same items and order, only Flow hidden), the app's own dock and the ERPNext dock (Setup, Accounts, Selling, Buying, Stock, ...) are unchanged, and the layer is in the manifest",
          len(layer) == 1 and same and only_flow and base_untouched and erp_ok and layer[0]["name"] in listed, f"{len(layer)} layer(s), hidden {[i['link_to'] for i in rows if i.get('hidden')]}")


def test_flow_button_rule_in_branding_app():
    """The 'Flow' button of the navigation bar is drawn whenever the user may read Flow Session (Administrator always may), so the branding app hides it with CSS and switches off its shortcut."""
    css = open(os.path.join(PKG, "public", "css", "brand.css")).read()
    js = open(os.path.join(PKG, "public", "js", "brand.js")).read()
    import re
    rule = re.search(r'\.dock-item\[aria-label="Flow"\][^{]*\.sidebar-flow[^{]*\{[^}]*display:\s*none\s*!important', css)
    ok = bool(rule) and "window.flow" in js and "toggle" in js
    check("branding app hides the 'Flow' button (dock and sidebar versions) with CSS and switches off its toggle/shortcut in brand.js (ships with the next image rebuild)", ok, "")


def test_arrange_list_hides_the_hidden_rows():
    """In the 'arrange navigation' list the rows that are switched off (Manufacturing, Projects, Quality, CRM, Support) are not shown at all (CSS in the branding app; ships with the next image rebuild)."""
    import re
    css = open(os.path.join(PKG, "public", "css", "brand.css")).read()
    ok = bool(re.search(r'\.ws-arrangement-item\.ws-item-hidden[^{]*\{[^}]*display:\s*none\s*!important', css))
    check("brand.css hides the switched-off rows of the arrange-navigation list", ok, "")


def test_site_opens_on_the_users_home_node():
    """Opening the site (the apps screen, exactly /desk) sends the user to their home: the POS screen for a counter person (Sales User who is not a System
    Manager), Setup Home for everyone else. Any other page is left alone. Logic in brand.js, run here in Node with pretend browser objects."""
    prog = """
global.window = global; global.addEventListener = () => {}; global.location = {pathname: "/"}; global.document = {addEventListener() {}, querySelectorAll() { return []; }, documentElement: {}};
global.MutationObserver = class { observe() {} }; global.setInterval = () => 0; global.frappe = {};
""" + open(os.path.join(PKG, "public", "js", "brand.js")).read() + """
const L = window.zkBrand.landing, SM = ["System Manager", "Sales User", "Accounts User"], C = ["Sales User", "Stock User"], A = ["Accounts Manager"];
console.log(JSON.stringify([L("/desk", SM), L("/desk/", SM), L("/desk", C), L("/desk", A), L("/desk", []),
  L("/desk/setup/home", A), L("/desk/selling/point-of-sale", C), L("/desk/purchase-order/new", SM), L("/", A), L("/", C), L("/", [])]));"""
    r = subprocess.run(["node", "-e", prog], capture_output=True, text=True)
    got = json.loads(r.stdout) if r.returncode == 0 else r.stderr[-300:]
    home, pos = "/desk/setup/home", "/desk/selling/point-of-sale"
    want = [home, home, pos, home, "", "", "", "", home, pos, ""]
    # roles that arrive late (frappe.boot.user.roles filled in after the page has loaded) must still redirect
    late = """
const ticks = []; global.window = global; global.addEventListener = () => {}; global.setInterval = (f) => { ticks.push(f); return ticks.length; }; global.clearInterval = () => {};
global.location = {pathname: "/desk", replace(u) { global.went = u; }, assign() {}}; global.document = {addEventListener() {}, querySelectorAll() { return []; }};
global.MutationObserver = class { observe() {} }; global.frappe = {};
""" + open(os.path.join(PKG, "public", "js", "brand.js")).read() + """
ticks.forEach(f => f()); const before = global.went;
frappe.boot = {user: {roles: ["Accounts Manager"]}}; ticks.forEach(f => f());
console.log(JSON.stringify([before || "", global.went || ""]));"""
    r2 = subprocess.run(["node", "-e", late], capture_output=True, text=True)
    got2 = json.loads(r2.stdout) if r2.returncode == 0 else r2.stderr[-300:]
    hooks = open(os.path.join(PKG, "hooks.py")).read()
    check("the page's script and style addresses carry a version stamp (?v=), so Chrome fetches a fresh copy after each image change", "brand.js?v=" in hooks and "brand.css?v=" in hooks, "")
    check("the redirect still happens when the roles arrive a moment after the page loads (and does nothing before they arrive)", got2 == ["", home], str(got2))
    check("opening the site on the apps screen (/desk) goes to Setup Home, or to the POS screen for a counter person; other pages, and an empty role list are left alone; '/' counts as the apps screen", got == want, str(got))


def test_logo_click_goes_to_the_users_home():
    """Clicking the Z logo (the dock's 'shell-header' link, which points at the one-tile apps screen) opens Setup Home for the owner/accounts/admin and the POS screen
    for a counter person (Sales User who is not a System Manager). Done in brand.js (ships with the next image rebuild)."""
    js = open(os.path.join(PKG, "public", "js", "brand.js")).read()
    ok = all(w in js for w in ('shell-header', '/desk/setup/home', '/desk/selling/point-of-sale', 'System Manager', 'Sales User', 'preventDefault'))
    check("brand.js sends the logo click to Setup Home (everyone else) or the POS screen (Sales User who is not System Manager)", ok, "")


def test_new_image_carries_the_new_rules_and_z():
    """The image holds the tile-label rule, the Flow rule, the Z as the 'logo' and the same brand.json as scripts/ (so the one restart ships all of them)."""
    rc, out, err = in_image("cd /home/frappe/frappe-bench/apps/zunkiree_pharma/zunkiree_pharma && cat public/css/brand.css public/js/brand.js && echo ===JSON && cat brand.json && echo ===LOGO && ls public/images")
    b = json.load(open(BRAND_JSON))
    ok = (rc == 0 and "white-space: normal !important" in out and '.dock-item[aria-label="Flow"]' in out and "window.flow" in out
          and json.loads(out.split("===JSON")[1].split("===LOGO")[0].strip()) == b and out.split("===LOGO")[1].strip() == "logo-main.png")
    check("the new image carries the tile-label rule, the Flow rule and the logo (the only image), and its baked brand.json equals scripts/brand.json", ok, err[-100:])


# ---------- Task 17: retailer, not a manufacturer: Manufacturing module hidden, Manufacturer list kept ----------
def test_manufacturing_hidden_from_the_dock():
    erp.login()
    layer = erp.get("Dock", fields=["name"], filters=[["app", "=", "erpnext"], ["standard", "=", 0], ["user", "=", ""]])["data"]
    rows = erp.doc("Dock", layer[0]["name"])["data"]["items"] if layer else []
    base = erp.doc("Dock", "erpnext")["data"]["items"]
    listed = {e[1] for e in ss._load()["created"] if e[0] == "Dock"}
    hidden_base = {i["link_to"] for i in base if i.get("hidden")}
    shown = [i["link_to"] for i in rows if not i.get("hidden")]
    keep = ["Setup", "Accounts", "Selling", "Buying", "Stock", "Assets"]
    ok = (len(layer) == 1 and [i["link_to"] for i in rows] == [i["link_to"] for i in base]
          and {i["link_to"] for i in rows if i.get("hidden")} == hidden_base | {"Manufacturing", "Projects", "Quality"} and all(k in shown for k in keep)
          and all(not i.get("hidden") for i in base if i["link_to"] in ("Manufacturing", "Projects", "Quality")) and layer[0]["name"] in listed)
    check("Manufacturing, Projects and Quality are hidden from the navigation bar for everyone (site layer of the ERPNext dock; Setup, Accounts, Selling, Buying, Stock and Assets stay; the app's own dock untouched; in the manifest)", ok, f"{len(layer)} layer(s), shown {shown}")


def test_manufacturer_list_one_click_from_stock_and_buying():
    erp.login()
    res = {}
    for module in ("Stock", "Buying"):
        links = []
        for r in erp.get("Custom Sidebar", fields=["name"], filters=[["module", "=", module]])["data"]:
            # an ADDED, visible, top-level row labelled 'Manufacturer' (a row without added=1 is a reference to a base item that does not exist and is silently skipped)
            links += [(i.get("link_to"), i.get("hidden") or 0) for i in erp.doc("Custom Sidebar", r["name"])["data"]["sidebar_items"]
                      if i.get("added") == 1 and i.get("label") == "Manufacturer" and not i.get("child") and i.get("type") == "Link"]
        res[module] = ("Manufacturer", 0) in links
    stock_items = [i.get("link_to") for i in erp.doc("Sidebar", "Stock")["data"]["items"]]
    stock_layer = [i for r in erp.get("Custom Sidebar", fields=["name"], filters=[["module", "=", "Stock"]])["data"] for i in erp.doc("Custom Sidebar", r["name"])["data"]["sidebar_items"]]
    qi_hidden = any(i.get("link_to") == "Quality Inspection" and i.get("hidden") for i in stock_layer)
    others_hidden = sorted(i.get("link_to") for i in stock_layer if i.get("hidden"))
    check("'Manufacturer' is linked in the Stock and Buying sidebars (Custom Sidebar layers); in Stock only 'Material Request' (earlier) and 'Quality Inspection' are hidden; Stock Entry is still in the Stock sidebar",
          all(res.values()) and "Stock Entry" in stock_items and qi_hidden and others_hidden == ["Material Request", "Quality Inspection"], f"{res} hidden in Stock layer: {others_hidden}")


def test_item_form_manufacturing_tab_hidden_manufacturer_kept():
    erp.login()
    ps = erp.doc("Property Setter", "Item-manufacturing-hidden").get("data") or {}
    m = erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": "Item"})["docs"]
    fields = next(d for d in m if d["name"] == "Item")["fields"]
    names = [f["fieldname"] for f in fields]
    tab = next(f for f in fields if f["fieldname"] == "manufacturing")
    qtab = next(f for f in fields if f["fieldname"] == "quality_tab")
    first_other_tab = names.index("accounting")
    keep = ["default_item_manufacturer", "default_manufacturer_part_no", "item_name", "item_group"]
    in_details = all(names.index(k) < first_other_tab for k in keep)
    still = all(k in names for k in ("default_bom", "include_item_in_manufacturing", "is_sub_contracted_item"))  # fields still exist (only the tab is hidden)
    saved = "_error" not in erp.update("Item", "TEST-ITEM-B", {"item_name": erp.doc("Item", "TEST-ITEM-B")["data"]["item_name"]})
    check("the Item form's Manufacturing and Quality tabs are hidden; Manufacturer and Manufacturer Part No. are on the Details tab; the BOM and inspection fields still exist; the Item still saves",
          ps.get("value") == "1" and tab.get("hidden") == 1 and qtab.get("hidden") == 1 and in_details and still and "quality_inspection_template" in names and saved,
          f"manufacturing hidden {tab.get('hidden')}, quality hidden {qtab.get('hidden')}, in details {in_details}, saved {saved}")


def test_manufacturing_hide_undo_and_redo():
    import tempfile, setup_branding as sb
    erp.login()
    m = ss._load()
    layer = [e for e in m["created"] if e[0] == "Dock" and erp.doc("Dock", e[1]).get("data", {}).get("app") == "erpnext"]
    setter = [e for e in m["created"] if e in (["Property Setter", "Item-manufacturing-hidden"], ["Property Setter", "Item-quality_tab-hidden"])]
    rest = [e for e in m["restore"] if e[:3] == ["Property Setter", "Item-main-field_order", "value"] or (e[0] == "Custom Sidebar" and e[2] == "sidebar_items")]
    tmp = os.path.join(tempfile.mkdtemp(), "m.json")
    json.dump({"created": layer + setter, "restore": rest}, open(tmp, "w"))

    def links(module):
        out = []
        for r in erp.get("Custom Sidebar", fields=["name"], filters=[["module", "=", module]])["data"]:
            out += [i.get("link_to") for i in erp.doc("Custom Sidebar", r["name"])["data"]["sidebar_items"]]
        return out
    try:
        subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "undo_selling.py")], check=True, capture_output=True, env={**os.environ, "SELLING_MANIFEST": tmp})
        back_layer = erp.get("Dock", fields=["name"], filters=[["app", "=", "erpnext"], ["standard", "=", 0], ["user", "=", ""]])["data"] == []
        item = next(d for d in erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": "Item"})["docs"] if d["name"] == "Item")["fields"]
        tab_back = all(next(f for f in item if f["fieldname"] == t).get("hidden") in (0, None) for t in ("manufacturing", "quality_tab"))
        qi_visible = not any(i.get("link_to") == "Quality Inspection" and i.get("hidden") for r in erp.get("Custom Sidebar", fields=["name"], filters=[["module", "=", "Stock"]])["data"]
                             for i in erp.doc("Custom Sidebar", r["name"])["data"]["sidebar_items"])
        links_back = "Manufacturer" not in links("Stock") and "Manufacturer" not in links("Buying") and "Material Request" in links("Stock") and qi_visible
        detail = f"layer gone {back_layer}, tab back {tab_back}, sidebar links reverted {links_back}"
    finally:
        for _ in range(4):
            try:
                sb.apply(BRAND_JSON)
                break
            except Exception as e:
                print("re-apply failed, retrying:", repr(e)[:80]); time.sleep(6)
    again = (erp.get("Dock", fields=["name"], filters=[["app", "=", "erpnext"], ["standard", "=", 0], ["user", "=", ""]])["data"] != []
             and "Manufacturer" in links("Stock") and "Manufacturer" in links("Buying"))
    check("undo brings back the Manufacturing dock entry, the Item form's Manufacturing tab and the old Stock/Buying sidebar rows (Manufacturer link gone); applying again hides and links them again", back_layer and tab_back and links_back and again, detail)


# ---------- Task 17: the Manufacturer stays a dropdown and the shop can add manufacturers ----------
MFR_PERMS = {  # role: (read, write, create, delete)
    "Purchase User": (1, 1, 1, 0), "Purchase Manager": (1, 1, 1, 0), "Stock Manager": (1, 1, 1, 1), "System Manager": (1, 1, 1, 1),
    "Stock User": (1, 0, 0, 0), "Accounts User": (1, 0, 0, 0), "Accounts Manager": (1, 0, 0, 0)}


MFR_EXTRA = {  # role: (report, print, email, export, share); the lead's ruling: export and share only System Manager
    "Purchase User": (1, 1, 1, 0, 0), "Purchase Manager": (1, 1, 1, 0, 0), "Stock Manager": (1, 1, 1, 0, 0), "System Manager": (1, 1, 1, 1, 1),
    "Stock User": (1, 1, 1, 0, 0), "Accounts User": (1, 1, 1, 0, 0), "Accounts Manager": (1, 1, 1, 0, 0)}


def _mfr_meta():
    r = erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": "Manufacturer"})["docs"][0]
    return r


def test_manufacturer_quick_entry():
    erp.login()
    m = _mfr_meta()
    f = {x["fieldname"]: x for x in m["fields"]}
    check("'Create a new Manufacturer' from any dropdown opens a short pop-up: quick entry on, Short Name required, Full Name offered", m.get("quick_entry") == 1 and f["short_name"].get("reqd") == 1
          and f["full_name"].get("allow_in_quick_entry") == 1, f"quick_entry {m.get('quick_entry')}, full_name qe {f['full_name'].get('allow_in_quick_entry')}")


def test_manufacturer_permissions():
    erp.login()
    m = _mfr_meta()
    got = {p["role"]: tuple(int(p.get(k) or 0) for k in ("read", "write", "create", "delete")) for p in m["permissions"] if p["permlevel"] == 0}
    extra = {p["role"]: tuple(int(p.get(k) or 0) for k in ("report", "print", "email", "export", "share")) for p in m["permissions"] if p["permlevel"] == 0}
    table_ok = all(got.get(r) == want for r, want in MFR_PERMS.items()) and all(extra.get(r) == want for r, want in MFR_EXTRA.items())
    n = "TEST-Maker Perm Check"
    erp.call("DELETE", "/api/resource/Manufacturer/" + n.replace(" ", "%20"))
    with as_user("test-shopadmin@example.com"):      # Purchase Manager/User and Stock Manager: may add and edit
        c = erp.create("Manufacturer", {"short_name": n, "full_name": "TEST Maker Perm Check Ltd"})
        u = erp.update("Manufacturer", n, {"full_name": "TEST changed"}) if "_error" not in c else c
    with as_user("test-approver@example.com"):       # Purchase Manager/User only (no Stock Manager): may add, may not delete
        a = erp.create("Manufacturer", {"short_name": n + " 2"})
        d = erp.call("DELETE", "/api/resource/Manufacturer/" + (n + " 2").replace(" ", "%20")) if "_error" not in a else a
    with as_user("test-seller@example.com"):         # Sales/Accounts/Stock User: read only
        s = erp.create("Manufacturer", {"short_name": n + " 3"})
        rd = erp.call("GET", "/api/resource/Manufacturer/TEST-Maker%20A")
    for x in (n, n + " 2", n + " 3"):
        erp.call("DELETE", "/api/resource/Manufacturer/" + x.replace(" ", "%20"))
    user_ok = "_error" not in c and "_error" not in u and "_error" not in a and "_error" in d and "_error" in s and "_error" not in rd
    check("Manufacturer permissions are explicit: Purchase User/Manager add and edit (no delete), Stock Manager and System Manager also delete, Stock/Accounts roles read only; checked with real users (test records removed)",
          table_ok and user_ok, f"table {got}; add/edit {c.get('_error')}/{u.get('_error')}, approver add {a.get('_error')} delete {d.get('_error')}, seller add {s.get('_error')}")


def test_manufacturer_access_undo_and_redo():
    import tempfile, setup_branding as sb
    erp.login()
    m = ss._load()
    created = [e for e in m["created"] if e[0] == "Property Setter" and e[1].startswith("Manufacturer-")]
    tmp = os.path.join(tempfile.mkdtemp(), "m.json")
    json.dump({"created": created, "restore": [], "reset_perms": ["Manufacturer"]}, open(tmp, "w"))
    try:
        subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "undo_selling.py")], check=True, capture_output=True, env={**os.environ, "SELLING_MANIFEST": tmp})
        mm = _mfr_meta()
        got = {p["role"]: tuple(int(p.get(k) or 0) for k in ("read", "write", "create", "delete")) for p in mm["permissions"] if p["permlevel"] == 0}
        back = mm.get("quick_entry") in (0, None) and "Purchase User" not in got and got.get("Stock Manager") == (1, 1, 1, 1)
        detail = f"quick_entry {mm.get('quick_entry')}, roles {sorted(got)}"
    finally:
        for _ in range(4):
            try:
                sb.apply(BRAND_JSON)
                break
            except Exception as e:
                print("re-apply failed, retrying:", repr(e)[:80]); time.sleep(6)
    mm = _mfr_meta()
    again = mm.get("quick_entry") == 1 and any(p["role"] == "Purchase User" and p.get("create") for p in mm["permissions"])
    check("undo gives the Manufacturer back ERPNext's own quick entry and permissions; applying again restores the pop-up and the purchasing roles' rights", back and again, detail)


# ---------- Task 18: several units per medicine ----------
UNIT_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "unit_rules.js")
UMED, UBAND = "TEST-UNIT-MED", "TEST-UNIT-BANDAGE"


def test_unit_piece_and_whole_numbers():
    erp.login()
    u = {x["name"]: x["must_be_whole_number"] for x in erp.get("UOM", fields=["name", "must_be_whole_number"], filters=[["name", "in", ["Pcs", "Strip", "Box", "Nos"]]])["data"]}
    check("unit 'Pcs' exists; Pcs, Strip and Box take whole numbers only; Nos is untouched and not renamed", u.get("Pcs") == 1 and u.get("Strip") == 1 and u.get("Box") == 1 and "Nos" in u, str(u))


def test_unit_stock_settings():
    erp.login()
    s = erp.doc("Stock Settings", "Stock Settings")["data"]
    m = ss._load()
    rest = {(e[1], e[2]): e[3] for e in m["restore"] if e[0] == "Stock Settings"}
    check("Stock Settings: default unit is Pcs and 'only units defined on the item' is on (old values kept in the manifest)",
          s.get("stock_uom") == "Pcs" and s.get("allow_uom_with_conversion_rate_defined_in_item") == 1
          and rest.get(("Stock Settings", "stock_uom")) == "Nos" and rest.get(("Stock Settings", "allow_uom_with_conversion_rate_defined_in_item")) in (0, None, "0"),
          f"{s.get('stock_uom')} {s.get('allow_uom_with_conversion_rate_defined_in_item')} {rest}")


def _unit_table(item):
    return {r["uom"]: r["conversion_factor"] for r in erp.doc("Item", item)["data"]["uoms"]}


def test_unit_test_items_and_untouched_items():
    erp.login()
    a, b = erp.doc("Item", UMED).get("data") or {}, erp.doc("Item", UBAND).get("data") or {}
    ok = (a.get("stock_uom") == "Pcs" and a.get("sales_uom") == "Strip" and a.get("item_group") == "Medicine" and a.get("has_batch_no") == 1
          and _unit_table(UMED) == {"Pcs": 1, "Strip": 10, "Box": 100}
          and b.get("stock_uom") == "Pcs" and not b.get("sales_uom") and _unit_table(UBAND) == {"Pcs": 1, "Box": 12})
    old = erp.doc("Item", "1234")["data"]
    left = old.get("stock_uom") == "Strip" and erp.doc("Item", "TEST-ITEM-B")["data"].get("stock_uom") == "Nos"
    check("test medicine (Pcs, Strip = 10, Box = 100, sold in Strip) and test bandage (Pcs, Box = 12) exist; item 1234 and the old Nos items are untouched", ok and left, f"{a.get('stock_uom')} {a.get('sales_uom')} {b.get('stock_uom')}")


def test_unit_dropdown_lists_only_the_items_units():
    erp.login()
    out = {}
    for it in (UMED, UBAND):
        r = erp.call("GET", "/api/method/frappe.desk.search.search_link", params={"doctype": "UOM", "txt": "", "page_length": 50, "query": "erpnext.controllers.queries.get_item_uom_query", "filters": json.dumps({"item_code": it})})
        out[it] = sorted(x["value"] for x in r.get("message", []))
    check("the unit dropdown lists only the item's own units (medicine: Box, Pcs, Strip; bandage: Box, Pcs), for every item", out == {UMED: ["Box", "Pcs", "Strip"], UBAND: ["Box", "Pcs"]}, str(out))


def test_unit_rules_logic_node():
    prog = open(UNIT_JS).read() + """
console.log(JSON.stringify([zkMrpPiece(1000, 100), zkMrpPiece(100, 10), zkMrpPiece(100, 7), zkMrpPiece(50, 0), zkMrpPiece(50, ""), zkMrpPiece(0, 10),
  zkUnitProblem("X", "Box", "Pcs", ["Pcs", "Strip"]) !== "", zkUnitProblem("X", "Strip", "Pcs", ["Pcs", "Strip"]), zkUnitProblem("X", "Pcs", "Pcs", []), zkUnitProblem("", "Box", "Pcs", [])]));"""
    r = subprocess.run(["node", "-e", prog], capture_output=True, text=True)
    got = json.loads(r.stdout) if r.returncode == 0 else r.stderr[-150:]
    check("unit rules (MRP per piece = MRP of the unit bought / factor, 100 over 7 = 14.2857; a unit missing from the item table is flagged), tested with Node",
          got == [10, 10, 14.2857, 50, 50, 0, True, "", "", ""], str(got))


def test_unit_scripts_installed():
    erp.login()
    rule = open(UNIT_JS).read().strip()
    names = {"Purchase Order": "TEST-Purchase Order units", "Purchase Receipt": "TEST-Purchase Receipt units", "Purchase Invoice": "TEST-Purchase Invoice units"}
    ok = {}
    for dt, n in names.items():
        cs = erp.doc("Client Script", n).get("data") or {}
        ok[dt] = cs.get("dt") == dt and bool(cs.get("enabled")) and rule in (cs.get("script") or "") and "zkUnitProblem" in cs.get("script", "")
    mrp = {dt: rule in (erp.doc("Client Script", f"TEST-{dt} bonus").get("data") or {}).get("script", "") and "zkMrpPiece" in (erp.doc("Client Script", f"TEST-{dt} bonus").get("data") or {}).get("script", "") for dt in ("Purchase Receipt", "Purchase Invoice")}
    lab = erp.doc("Custom Field", "Purchase Receipt Item-custom_mrp_strip").get("data", {}).get("label")
    item_cs = (erp.doc("Client Script", "TEST-Item default units").get("data") or {}).get("script", "")
    check("Client Scripts refuse a unit missing from the item table (PO, receipt, invoice); the MRP script divides by the row factor; MRP field says 'per unit bought'; new medicines default to Strip",
          all(ok.values()) and all(mrp.values()) and lab == "MRP per unit bought" and "Strip" in item_cs, f"{ok} {mrp} {lab} {bool(item_cs)}")


def test_unit_grid_columns_show_unit_and_factor():
    erp.login()
    out = {}
    for dt in ("Purchase Order Item", "Purchase Receipt Item", "Purchase Invoice Item"):
        fields = next(d for d in erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": dt})["docs"] if d["name"] == dt)["fields"]
        cols = {f["fieldname"] for f in fields if f.get("in_list_view")}
        out[dt] = ("uom" in cols, "conversion_factor" in cols)
    ok = all(v == (True, False) for v in out.values())  # the unit is a column on all three tables; its factor (pieces per unit) is in the pop-up (2026-12-04)
    check("order, receipt and invoice tables show the unit as a column; the pieces-per-unit factor is in the row pop-up", ok, str(out))


def test_unit_report_lists_rows_with_missing_unit():
    erp.login()
    rep = erp.doc("Report", "TEST-Unit not in item table").get("data") or {}
    r = erp.call("GET", "/api/method/frappe.desk.query_report.run", params={"report_name": "TEST-Unit not in item table", "filters": "{}"})
    rows = (r.get("message") or {}).get("result") or []
    flat = " ".join(str(x) for x in rows)
    check("safety-net report 'Unit not in item table' exists and lists the old rows that use Box or Strip without a unit-table row (API and import can skip the browser check)",
          rep.get("ref_doctype") and len(rows) >= 4 and "Box" in flat and "Strip" in flat, f"{len(rows)} rows")


def test_unit_legacy_field_hidden():
    erp.login()
    cf = erp.doc("Custom Field", "Item-custom_pieces_per_strip").get("data") or {}
    check("the old 'Pieces per strip' field is kept but hidden and marked as not used", cf.get("hidden") == 1 and "not used" in (cf.get("label") or ""), f"{cf.get('hidden')} {cf.get('label')}")


def _unit_receipt(remarks, code, expiry, uom, cf, qty, mrp_unit):
    ex = erp.get("Purchase Receipt", fields=["name"], filters=[["remarks", "=", remarks], ["docstatus", "=", 1]])["data"]
    if ex:
        return ex[0]["name"]
    b = f"{UMED}-{code}"
    if not erp.doc("Batch", b).get("data"):
        assert "_error" not in erp.create("Batch", {"batch_id": b, "item": UMED, "expiry_date": expiry})
    r = erp.create("Purchase Receipt", {"supplier": "TEST-Supplier", "company": "Test Pharmacy", "remarks": remarks, "items": [{
        "item_code": UMED, "uom": uom, "conversion_factor": cf, "qty": qty, "received_qty": qty, "rate": 2 * cf, "warehouse": "Stores - TP", "use_serial_batch_fields": 1, "batch_no": b,
        "custom_batch_code": code, "custom_expiry_date": expiry, "custom_paid_qty": qty, "custom_bonus_qty": 0, "custom_bill_rate": 2 * cf,
        "custom_mrp_strip": mrp_unit, "custom_mrp_piece": mrp_unit / cf}]})
    assert "_error" not in r, r
    s = erp.submit("Purchase Receipt", r["data"]["name"])
    assert "_error" not in s, s
    return r["data"]["name"]


def _unit_stock():
    """Receipts made once: E1 (expires first) 4 pieces received LAST; E2 one Box = 100 pieces; E3 two Strips = 20 pieces. All MRP 10 per piece."""
    _unit_receipt("TEST-unit-recv-E2-box", "E2", "2028-01-31", "Box", 100, 1, 1000)
    time.sleep(1.2)
    _unit_receipt("TEST-unit-recv-E3-strip", "E3", "2029-01-31", "Strip", 10, 2, 100)
    time.sleep(1.2)
    _unit_receipt("TEST-unit-recv-E1-piece", "E1", "2027-01-31", "Pcs", 1, 4, 10)


def test_unit_receipts_convert_and_price_follows():
    erp.login()
    _unit_stock()
    got = {}
    for rem, code in (("TEST-unit-recv-E1-piece", "E1"), ("TEST-unit-recv-E2-box", "E2"), ("TEST-unit-recv-E3-strip", "E3")):
        pr = erp.get("Purchase Receipt", fields=["name"], filters=[["remarks", "=", rem], ["docstatus", "=", 1]])["data"]
        row = erp.doc("Purchase Receipt", pr[0]["name"])["data"]["items"][0] if pr else {}
        got[code] = (row.get("uom"), row.get("stock_qty"))
    ss.setup_selling_prices()
    price = erp.get("Item Price", fields=["price_list_rate", "uom"], filters=[["item_code", "=", UMED], ["price_list", "=", "Standard Selling"]])["data"]
    check("a Box (x100), a Strip (x10) and a Pcs receipt put 100, 20 and 4 pieces into stock (stock quantity of each receipt row); the selling price per piece is 10 from every unit",
          got == {"E1": ("Pcs", 4.0), "E2": ("Box", 100.0), "E3": ("Strip", 20.0)} and price and price[0]["price_list_rate"] == 10 and price[0]["uom"] == "Pcs", f"{got} {price}")


def test_unit_pos_lists_item_in_strip_with_strip_price():
    erp.login()
    r = erp.call("GET", "/api/method/erpnext.selling.page.point_of_sale.point_of_sale.get_items", params={"start": 0, "page_length": 20, "price_list": "Standard Selling", "item_group": "All Item Groups", "pos_profile": ss.PROFILE, "search_term": UMED})
    it = next((x for x in (r.get("message") or {}).get("items", []) if x["item_code"] == UMED), {})
    pieces = sum(erp.doc("Batch", f"{UMED}-{c}")["data"].get("batch_qty") or 0 for c in ("E1", "E2", "E3"))
    check("the POS lists the test medicine in Strip (its default sale unit) at 100 per strip (10 x 10); stock shown in whole strips (pieces in stock // 10)",
          it.get("uom") == "Strip" and it.get("price_list_rate") == 100 and it.get("actual_qty") == pieces // 10, f"{it.get('uom')} {it.get('price_list_rate')} {it.get('actual_qty')} (pieces {pieces})")


def _strip_sale(qty, remarks, rate=100, uom="Strip", cf=10):
    body = {"customer": "Walk-in", "company": "Test Pharmacy", "is_pos": 1, "pos_profile": "TEST-Counter-1", "update_stock": 1, "set_warehouse": "Stores - TP",
            "taxes_and_charges": "Nepal Tax - TP", "remarks": remarks,
            "items": [{"item_code": UMED, "qty": qty, "uom": uom, "conversion_factor": cf, "rate": rate, "warehouse": "Stores - TP"}],
            "payments": [{"mode_of_payment": "Cash", "amount": qty * rate}]}
    return erp.create("Sales Invoice", body)


def test_unit_strip_sale_vat_stock_and_earliest_expiry():
    erp.login()
    _unit_stock()
    ex = erp.get("Sales Invoice", fields=["name"], filters=[["remarks", "=", "TEST-U1-strip-sale"], ["docstatus", "=", 1]])["data"]
    if not ex:
        r = _strip_sale(1, "TEST-U1-strip-sale")
        assert "_error" not in r, r
        s = erp.submit("Sales Invoice", r["data"]["name"])
        if "_error" in s:
            drop(r["data"]["name"]); check("a Strip sale could be submitted", False, str(s.get("msg", ""))[:150]); return
        ex = [{"name": r["data"]["name"]}]
    inv = erp.doc("Sales Invoice", ex[0]["name"])["data"]
    row = inv["items"][0]
    bundle = erp.doc("Serial and Batch Bundle", row["serial_and_batch_bundle"])["data"]
    took = {e["batch_no"]: abs(e["qty"]) for e in bundle["entries"]}
    left = {c: erp.doc("Batch", f"{UMED}-{c}")["data"].get("batch_qty") for c in ("E1", "E2", "E3")}
    got = (inv["net_total"], inv["total_taxes_and_charges"], inv["grand_total"], row["stock_qty"])
    check("1 Strip = 10 pieces: VAT-inside exact (net 88.50, VAT 11.50, total 100), stock lowered by 10 pieces, taken earliest expiry first (4 from E1, 6 from E2); batches left 0 / 94 / 20",
          got == (88.5, 11.5, 100.0, 10.0) and took == {f"{UMED}-E1": 4.0, f"{UMED}-E2": 6.0} and left == {"E1": 0, "E2": 94, "E3": 20}, f"{got} {took} {left}")


def test_unit_stock_check_across_units():
    erp.login()
    _unit_stock()
    total = sum(erp.doc("Batch", f"{UMED}-{c}")["data"].get("batch_qty") or 0 for c in ("E1", "E2", "E3"))
    r = _strip_sale(int(total // 10) + 1, "TEST-U2-too-many")
    if "_error" in r:
        check("too many Strips are refused", False, str(r.get("msg", ""))[:150]); return
    n = r["data"]["name"]
    s = erp.submit("Sales Invoice", n)
    drop(n)
    after = sum(erp.doc("Batch", f"{UMED}-{c}")["data"].get("batch_qty") or 0 for c in ("E1", "E2", "E3"))
    check("selling more Strips than the pieces in stock allow (qty x 10 > stock) is refused at submit and stock does not move", "_error" in s and after == total, f"{total} -> {after}; {str(s.get('msg', ''))[:100]}")


def test_unit_bill_strip_two_batches_box_mixed_and_piece_only():
    erp.login()
    _unit_stock()
    inv = erp.get("Sales Invoice", fields=["name"], filters=[["remarks", "=", "TEST-U1-strip-sale"], ["docstatus", "=", 1]])["data"]
    t1 = bill_text(inv[0]["name"]) if inv else ""
    rows1 = bill_rows(t1)
    strip_ok = len(rows1) == 2 and "0.4 Strip" in rows1[0] and "40.00" in rows1[0] and "0.6 Strip" in rows1[1] and "60.00" in rows1[1] and rows1[0].count("100.00") == 1
    box = erp.create("Sales Invoice", {"customer": "Walk-in", "company": "Test Pharmacy", "is_pos": 1, "pos_profile": "TEST-Counter-1", "update_stock": 1, "set_warehouse": "Stores - TP",
          "taxes_and_charges": "Nepal Tax - TP", "remarks": "TEST-U3-print-only", "items": [
              {"item_code": UMED, "qty": 1, "uom": "Box", "conversion_factor": 100, "rate": 1000, "warehouse": "Stores - TP"},
              {"item_code": UMED, "qty": 3, "uom": "Pcs", "conversion_factor": 1, "rate": 10, "warehouse": "Stores - TP"}],
          "payments": [{"mode_of_payment": "Cash", "amount": 1030}]})
    assert "_error" not in box, box
    try:
        t2 = bill_text(box["data"]["name"])
    finally:
        drop(box["data"]["name"])
    rows2 = bill_rows(t2)
    mixed_ok = len(rows2) == 2 and "1 Box" in rows2[0] and "1000.00" in rows2[0] and "Pcs" not in rows2[1] and "Strip" not in rows2[1] and " 3 " in rows2[1] and "10.00" in rows2[1] and "30.00" in rows2[1]
    n = bill_draft(100)
    try:
        t3 = bill_text(n)
    finally:
        drop(n)
    plain = not any(w in t3 for w in ("Strip", "Box", "Pcs", "Nos"))
    check("bill: a Strip sale over two batches prints 0.4 Strip / 0.6 Strip with per-strip rate and amounts 40.00 / 60.00; a Box line prints '1 Box' at the per-box rate; a Pcs line prints no unit; a plain old bill is unchanged (no unit text)",
          strip_ok and mixed_ok and plain, f"strip {strip_ok} {rows1} mixed {mixed_ok} {rows2} plain {plain}")


def test_unit_undo_and_redo():
    import tempfile
    erp.login()
    m = ss._load()
    keep = ("UOM", "Report", "Client Script", "Item", "Item Price", "Custom Field")
    created = [e for e in m["created"] if (e[0] == "Custom Field" and e[1] in ("Item-custom_pcs_per_strip", "Item-custom_strips_per_box")) or (e[0] == "Client Script" and ("units" in e[1] or "default units" in e[1])) or (e[0] == "Report" and "Unit not in" in e[1])]
    rest = [e for e in m["restore"] if (e[0] == "UOM") or (e[0] == "Stock Settings" and e[2] in ("stock_uom", "allow_uom_with_conversion_rate_defined_in_item")) or (e[0] == "Custom Field" and "pieces_per_strip" in e[1])]
    tmp = os.path.join(tempfile.mkdtemp(), "m.json")
    json.dump({"created": created, "restore": rest}, open(tmp, "w"))
    try:
        subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "undo_selling.py")], check=True, capture_output=True, env={**os.environ, "SELLING_MANIFEST": tmp})
        s = erp.doc("Stock Settings", "Stock Settings")["data"]
        st = erp.doc("UOM", "Strip")["data"]
        cf = erp.doc("Custom Field", "Item-custom_pieces_per_strip")["data"]
        gone = not erp.doc("Custom Field", "Item-custom_pcs_per_strip").get("data") and not erp.doc("Custom Field", "Item-custom_strips_per_box").get("data")
        undone = gone and (s.get("stock_uom") == "Nos" and s.get("allow_uom_with_conversion_rate_defined_in_item") == 0 and st.get("must_be_whole_number") == 0 and cf.get("hidden") == 0
                  and not erp.doc("Client Script", "TEST-Purchase Order units").get("data") and not erp.doc("Report", "TEST-Unit not in item table").get("data"))
        detail = f"stock uom {s.get('stock_uom')}, flag {s.get('allow_uom_with_conversion_rate_defined_in_item')}, Strip whole {st.get('must_be_whole_number')}, legacy hidden {cf.get('hidden')}"
    finally:
        for _ in range(4):
            try:
                import setup_units
                setup_units.apply()
                break
            except Exception as e:
                print("re-apply failed, retrying:", repr(e)[:80]); time.sleep(6)
    s2 = erp.doc("Stock Settings", "Stock Settings")["data"]
    again = s2.get("stock_uom") == "Pcs" and s2.get("allow_uom_with_conversion_rate_defined_in_item") == 1 and erp.doc("UOM", "Strip")["data"].get("must_be_whole_number") == 1 and bool(erp.doc("Client Script", "TEST-Purchase Order units").get("data"))
    again = again and bool(erp.doc("Custom Field", "Item-custom_pcs_per_strip").get("data")) and bool(erp.doc("Custom Field", "Item-custom_strips_per_box").get("data"))
    check("undo gives back the old unit settings (default Nos, any unit, Strip with decimals, 'Pieces per strip' visible, no unit scripts or report); applying again restores them", undone and again, detail)


def _item_order():
    m = erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": "Item"})["docs"]
    return next(d for d in m if d["name"] == "Item")["fields"]


def test_unit_boxes_fields_on_details_tab():
    erp.login()
    fields = _item_order()
    names = [f["fieldname"] for f in fields]
    a = next((f for f in fields if f["fieldname"] == "custom_pcs_per_strip"), {})
    b = next((f for f in fields if f["fieldname"] == "custom_strips_per_box"), {})
    pos = lambda n: names.index(n) if n in names else 10 ** 6
    ok = (a.get("fieldtype") == "Int" and a.get("label") == "Pcs per Strip" and b.get("fieldtype") == "Int" and b.get("label") == "Strips per Box"
          and not a.get("hidden") and not b.get("hidden") and not a.get("reqd") and not b.get("reqd")
          and pos("stock_uom") < pos("custom_pcs_per_strip") < pos("custom_strips_per_box") < pos("accounting")
          and not a.get("allow_in_quick_entry") and not b.get("allow_in_quick_entry"))
    check("Item form, Details tab, next to the unit: whole-number boxes 'Pcs per Strip' and 'Strips per Box' (optional, not in the quick-add pop-up)", ok, f"{a.get('label')} {b.get('label')} {pos('custom_pcs_per_strip')} {pos('custom_strips_per_box')} {pos('accounting')}")


def test_unit_boxes_rule_logic_node():
    prog = open(UNIT_JS).read() + """
const rows = [{uom: "Pcs", conversion_factor: 1}];
const bottle = {uom: "Bottle", conversion_factor: 30};
const f = (r, a, b) => { const x = zkUnitRows(r, a, b); return x.error ? "ERR" : x.rows.map(y => y.uom + ":" + y.conversion_factor).join(","); };
console.log(JSON.stringify([
  f(rows, 10, 100), f(rows, 15, 12), f(rows, 10, ""), f(rows, "", 12) , zkUnitRows(rows, "", 12).error !== "",
  f([...rows, {uom: "Strip", conversion_factor: 10}, {uom: "Box", conversion_factor: 1000}], 12, 100),
  f([...rows, bottle], 10, 10), f(rows, "", ""), f([...rows, {uom: "Strip", conversion_factor: 10}], "", ""), f(rows, 10.9, 2.2)]));"""
    r = subprocess.run(["node", "-e", prog], capture_output=True, text=True)
    got = json.loads(r.stdout) if r.returncode == 0 else r.stderr[-200:]
    want = ["Pcs:1,Strip:10,Box:1000", "Pcs:1,Strip:15,Box:180", "Pcs:1,Strip:10", "ERR", True, "Pcs:1,Strip:12,Box:1200", "Pcs:1,Bottle:30,Strip:10,Box:100", "Pcs:1", "Pcs:1,Strip:10", "Pcs:1,Strip:10,Box:20"]
    check("units from the two boxes: 10 and 100 -> Strip 10, Box 1000; 15 and 12 -> 15 and 180; only Strip; only Strips per Box is refused; editing updates the rows; a Bottle row stays; empty boxes change nothing; decimals are cut to whole numbers; tested with Node",
          got == want, str(got))


PURCHASE_CHECKS_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "purchase_checks.js")
CHECK_SCRIPTS = {"Purchase Receipt": "TEST-Purchase Receipt checks", "Purchase Order": "TEST-Purchase Order checks", "Purchase Invoice": "TEST-Purchase Invoice checks"}
MISSING_REPORT = "TEST-Missing purchase details"


def _run_form_script(script, doctype, frm):
    """Runs a Client Script in Node with a pretend form. Returns {"threw": message or None, "doc": the document after validate}."""
    import tempfile
    prog = """
const handlers = {};
global.__ = (s, a) => a ? s.replace(/\\{(\\d+)\\}/g, (m, i) => a[i]) : s;
global.frappe = {ui: {form: {on: (dt, h) => { handlers[dt] = Object.assign(handlers[dt] || {}, h); }}}, throw: m => { throw new Error(m); },
                 datetime: {get_today: () => "2026-12-04"}, model: {}};
global.flt = x => Number(x) || 0; global.cur_frm = null;
""" + script + """
const frm = %s; frm.set_df_property = () => {}; frm.set_value = (k, v) => { frm.doc[k] = v; };
let threw = null;
try { (handlers[%s].validate)(frm); } catch (e) { threw = e.message; }
console.log(JSON.stringify({threw: threw, doc: frm.doc}));""" % (json.dumps(frm), json.dumps(doctype))
    f = os.path.join(tempfile.mkdtemp(), "t.js")
    open(f, "w").write(prog)
    r = subprocess.run(["node", f], capture_output=True, text=True)
    return json.loads(r.stdout) if r.returncode == 0 else {"threw": "NODE ERROR " + r.stderr[-300:], "doc": {}}


def test_purchase_checks_logic_node():
    prog = open(PURCHASE_CHECKS_JS).read() + """
const med = {item_code: "X", item_group: "Medicine", custom_expiry_date: "2027-01-31", custom_mrp_strip: 100};
console.log(JSON.stringify([
  zkReceiptRowProblem(med),
  zkReceiptRowProblem({...med, custom_expiry_date: ""}) !== "",
  zkReceiptRowProblem({...med, custom_expiry_date: null}) !== "",
  zkReceiptRowProblem({...med, custom_mrp_strip: 0}) !== "",
  zkReceiptRowProblem({...med, custom_mrp_strip: ""}) !== "",
  zkReceiptRowProblem({item_code: "BAG", item_group: "Other (non-medicine)", custom_expiry_date: "", custom_mrp_strip: 0}),
  zkReceiptRowProblem({item_group: "Medicine"}),
  zkRequiredBy("2026-12-10", "2026-12-04", "2026-12-05"), zkRequiredBy("", "2026-12-04", "2026-12-05"), zkRequiredBy("", "", "2026-12-05"),
  zkBillNoProblem("INV-77"), zkBillNoProblem("   ") !== "", zkBillNoProblem(null) !== ""]));"""
    r = subprocess.run(["node", "-e", prog], capture_output=True, text=True)
    got = json.loads(r.stdout) if r.returncode == 0 else r.stderr[-200:]
    want = ["", True, True, True, True, "", "", "2026-12-10", "2026-12-04", "2026-12-05", "", True, True]
    check("purchase checks logic: a medicine row needs an expiry date and an MRP above 0; other items are not checked; Required By is the typed date, else the order date, else today; the supplier bill number must not be blank",
          got == want, str(got))


def test_purchase_checks_scripts_behave():
    erp.login()
    sc = {dt: (erp.doc("Client Script", n).get("data") or {}) for dt, n in CHECK_SCRIPTS.items()}
    installed = all(c.get("enabled") == 1 and c.get("dt") == dt and c.get("view") == "Form" and "zkReceiptRowProblem" in c.get("script", "") for dt, c in sc.items())
    med = {"idx": 1, "item_code": "X", "item_group": "Medicine", "custom_expiry_date": "2027-01-31", "custom_mrp_strip": 100}
    rcpt = lambda *rows: _run_form_script(sc["Purchase Receipt"].get("script", ""), "Purchase Receipt", {"doc": {"items": list(rows)}})
    a = rcpt(med)
    b = rcpt({**med, "custom_expiry_date": None})
    c = rcpt({**med, "custom_mrp_strip": 0})
    d = rcpt({"idx": 2, "item_code": "BAG", "item_group": "Other (non-medicine)", "custom_expiry_date": None, "custom_mrp_strip": 0})
    e = rcpt(med, {**med, "idx": 2, "custom_expiry_date": ""})
    order = _run_form_script(sc["Purchase Order"].get("script", ""), "Purchase Order", {"doc": {"transaction_date": "2026-12-04", "schedule_date": "", "items": [{"idx": 1, "schedule_date": ""}, {"idx": 2, "schedule_date": "2026-12-20"}]}})
    order2 = _run_form_script(sc["Purchase Order"].get("script", ""), "Purchase Order", {"doc": {"transaction_date": "2026-12-04", "schedule_date": "2026-12-12", "items": [{"idx": 1, "schedule_date": ""}]}})
    inv = lambda doc: _run_form_script(sc["Purchase Invoice"].get("script", ""), "Purchase Invoice", {"doc": doc})
    f1, f2, f3 = inv({"bill_no": ""}), inv({"bill_no": "B-1"}), inv({"bill_no": "", "is_return": 1})
    ok = (installed and a["threw"] is None
          and "Row 1" in (b["threw"] or "") and "Expiry" in (b["threw"] or "")
          and "Row 1" in (c["threw"] or "") and "MRP" in (c["threw"] or "")
          and d["threw"] is None and "Row 2" in (e["threw"] or "")
          and order["threw"] is None and order["doc"]["schedule_date"] == "2026-12-04" and order["doc"]["items"][0]["schedule_date"] == "2026-12-04" and order["doc"]["items"][1]["schedule_date"] == "2026-12-20"
          and order2["doc"]["schedule_date"] == "2026-12-12" and order2["doc"]["items"][0]["schedule_date"] == "2026-12-12"
          and "Supplier Invoice No" in (f1["threw"] or "") and f2["threw"] is None and f3["threw"] is None)
    check("the three Client Scripts do their job in a pretend form: receipt refuses a medicine row with no expiry or no MRP (names the row), lets other items and good rows through; order fills a missing Required By (header and rows) and keeps a typed one; invoice refuses a blank supplier bill number (returns are exempt)",
          ok, json.dumps([installed, a["threw"], b["threw"], c["threw"], d["threw"], e["threw"], order["threw"], f1["threw"], f2["threw"], f3["threw"]])[:400])


def test_missing_details_report():
    erp.login()
    rep = erp.doc("Report", MISSING_REPORT).get("data") or {}
    r = erp.call("GET", "/api/method/frappe.desk.query_report.run", params={"report_name": MISSING_REPORT, "filters": "{}"})
    res = (r.get("message") or {})
    cols = [c.get("label") if isinstance(c, dict) else str(c).split(":")[0] for c in res.get("columns", [])]
    check("safety-net report 'Missing purchase details' exists and runs: it lists medicine receipt rows without expiry or MRP and invoices without a supplier bill number (the browser checks can be skipped by API or import)",
          rep.get("ref_doctype") == "Purchase Receipt" and "_error" not in r and len(cols) >= 4 and "Problem" in cols, f"{cols} rows={len(res.get('result') or [])}")


def test_unit_boxes_script_installed():
    erp.login()
    cs = (erp.doc("Client Script", "TEST-Item default units").get("data") or {})
    s = cs.get("script", "")
    rule = open(UNIT_JS).read().strip()
    check("the Item Client Script carries the tested unit rule, fills the UOMs table on save from the two boxes and refuses Strips per Box without Pcs per Strip",
          rule in s and "zkUnitRows" in s and "custom_pcs_per_strip" in s and "custom_strips_per_box" in s and "frappe.throw" in s, f"{len(s)} chars")


def test_unit_boxes_item_without_numbers_still_saves():
    erp.login()
    r = erp.update("Item", UBAND, {"item_group": "Other (non-medicine)"})
    t = _unit_table(UBAND)
    check("an item with the boxes empty (e.g. made in the quick-add pop-up or by import) still saves and keeps its own unit rows (Pcs and Box 12)", "_error" not in r and t == {"Pcs": 1, "Box": 12}, str(t))


SYRUP = "TEST-UNIT-SYRUP"


def test_unit_liquid_units_exist_and_whole():
    erp.login()
    u = {x["name"]: (x["enabled"], x["must_be_whole_number"]) for x in erp.get("UOM", fields=["name", "enabled", "must_be_whole_number"], filters=[["name", "in", ["Bottle", "Carton", "Tube", "Vial"]]])["data"]}
    check("the units a liquid or cream product needs (Bottle, Carton, Tube, Vial) exist, are enabled and take whole numbers only (no ml selling)", sorted(u) == ["Bottle", "Carton", "Tube", "Vial"] and all(a == 1 and b == 1 for a, b in u.values()), str(u))


def _syrup_stock():
    ex = erp.get("Purchase Receipt", fields=["name"], filters=[["remarks", "=", "TEST-unit-recv-syrup-carton"], ["docstatus", "=", 1]])["data"]
    if ex:
        return
    b = f"{SYRUP}-S1"
    if not erp.doc("Batch", b).get("data"):
        assert "_error" not in erp.create("Batch", {"batch_id": b, "item": SYRUP, "expiry_date": "2028-06-30"})
    r = erp.create("Purchase Receipt", {"supplier": "TEST-Supplier", "company": "Test Pharmacy", "remarks": "TEST-unit-recv-syrup-carton", "items": [{
        "item_code": SYRUP, "uom": "Carton", "conversion_factor": 24, "qty": 1, "received_qty": 1, "rate": 48, "warehouse": "Stores - TP", "use_serial_batch_fields": 1, "batch_no": b,
        "custom_batch_code": "S1", "custom_expiry_date": "2028-06-30", "custom_paid_qty": 1, "custom_bonus_qty": 0, "custom_bill_rate": 48, "custom_mrp_strip": 2400, "custom_mrp_piece": 100}]})
    assert "_error" not in r, r
    s = erp.submit("Purchase Receipt", r["data"]["name"])
    assert "_error" not in s, s


def test_unit_liquid_item_receives_in_carton_sells_a_bottle():
    erp.login()
    d = erp.doc("Item", SYRUP).get("data") or {}
    tbl = _unit_table(SYRUP) if d else {}
    shape = d.get("stock_uom") == "Bottle" and tbl == {"Bottle": 1, "Carton": 24} and not d.get("custom_pcs_per_strip") and not d.get("custom_strips_per_box")
    if not shape:
        check("liquid test item: base unit Bottle, hand-added Carton = 24, both boxes empty and no Pcs or Strip rows", False, f"{d.get('stock_uom')} {tbl}"); return
    _syrup_stock()
    ex = erp.get("Sales Invoice", fields=["name"], filters=[["remarks", "=", "TEST-U4-bottle-sale"], ["docstatus", "=", 1]])["data"]
    if not ex:
        r = erp.create("Sales Invoice", {"customer": "Walk-in", "company": "Test Pharmacy", "is_pos": 1, "pos_profile": "TEST-Counter-1", "update_stock": 1, "set_warehouse": "Stores - TP",
            "taxes_and_charges": "Nepal Tax - TP", "remarks": "TEST-U4-bottle-sale", "items": [{"item_code": SYRUP, "qty": 1, "uom": "Bottle", "conversion_factor": 1, "rate": 100, "warehouse": "Stores - TP"}],
            "payments": [{"mode_of_payment": "Cash", "amount": 100}]})
        assert "_error" not in r, r
        s = erp.submit("Sales Invoice", r["data"]["name"])
        if "_error" in s:
            drop(r["data"]["name"]); check("a Bottle sale could be submitted", False, str(s.get("msg", ""))[:150]); return
        ex = [{"name": r["data"]["name"]}]
    inv = erp.doc("Sales Invoice", ex[0]["name"])["data"]
    left = erp.doc("Batch", f"{SYRUP}-S1")["data"].get("batch_qty")
    t = bill_text(inv["name"])
    rows = bill_rows(t)
    box = erp.create("Sales Invoice", {"customer": "Walk-in", "company": "Test Pharmacy", "is_pos": 1, "pos_profile": "TEST-Counter-1", "update_stock": 1, "set_warehouse": "Stores - TP",
          "taxes_and_charges": "Nepal Tax - TP", "remarks": "TEST-U5-print-only", "items": [{"item_code": SYRUP, "qty": 1, "uom": "Carton", "conversion_factor": 24, "rate": 2400, "warehouse": "Stores - TP"}],
          "payments": [{"mode_of_payment": "Cash", "amount": 2400}]})
    assert "_error" not in box, box
    try:
        t2 = bill_text(box["data"]["name"])
    finally:
        drop(box["data"]["name"])
    rows2 = bill_rows(t2)
    got = (inv["net_total"], inv["total_taxes_and_charges"], inv["grand_total"])
    check("liquid: received as 1 Carton = 24 bottles, sold 1 Bottle (no Strip involved): 23 left, VAT-inside exact, bill prints '1' with no unit text (the Bottle is the stock unit); a Carton line prints '1 Carton' at the per-carton rate",
          left == 23 and got == (88.5, 11.5, 100.0) and len(rows) == 1 and "Bottle" not in rows[0] and " 1 " in rows[0] and len(rows2) == 1 and "1 Carton" in rows2[0] and "2400.00" in rows2[0],
          f"left {left} {got} {rows} {rows2}")


def test_report_counter_staff_not_on_the_pos_profile():
    erp.login()
    n = "TEST-Counter staff not on the POS Profile"
    rep = erp.doc("Report", n).get("data") or {}
    r = erp.call("GET", "/api/method/frappe.desk.query_report.run", params={"report_name": n, "filters": "{}"})
    rows = (r.get("message") or {}).get("result") or []
    flat = {str(x["user"] if isinstance(x, dict) else x[0]) for x in rows}
    listed = {u["user"] for u in erp.doc("POS Profile", ss.PROFILE)["data"].get("applicable_for_users", [])}
    want = {"test-seller@example.com", "test-salesonly@example.com"} - listed
    check("safety-net report lists enabled Sales Users who are not on the POS Profile's user list (their opening dialog would be empty) and says who may open a session; the profile's own users are not listed",
          bool(rep) and want <= flat and not (listed & flat), f"{sorted(flat)[:6]} want {sorted(want)}")


SESSION_ON = {"read", "write", "create", "submit", "print", "report"}
SESSION_ALL = ("read", "write", "create", "delete", "submit", "cancel", "amend", "report", "export", "import", "print", "email", "share")


def _session_perms(dt):
    m = erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": dt})["docs"][0]
    return {p["role"]: {k for k in SESSION_ALL if int(p.get(k) or 0)} for p in m["permissions"] if p["permlevel"] == 0}


def test_sales_user_may_open_and_close_the_counter():
    erp.login()
    out, ok = {}, True
    for dt in ("POS Opening Entry", "POS Closing Entry"):
        pm = _session_perms(dt)
        su = pm.get("Sales User", set())
        out[dt] = sorted(su)
        ok = ok and su == SESSION_ON and {"create", "submit", "read"} <= pm.get("Sales Manager", set()) and {"create", "submit", "read"} <= pm.get("System Manager", set())
    check("Sales User may read, write, create and submit POS Opening Entry and POS Closing Entry (plus print and report) but not cancel, delete, amend, export or share; Sales Manager and System Manager keep theirs", ok, str(out))


def test_session_permissions_undo_and_redo():
    import tempfile
    erp.login()
    tmp = os.path.join(tempfile.mkdtemp(), "m.json")
    json.dump({"created": [], "restore": [], "reset_perms": ["POS Opening Entry", "POS Closing Entry"]}, open(tmp, "w"))
    try:
        subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "undo_selling.py")], check=True, capture_output=True, env={**os.environ, "SELLING_MANIFEST": tmp})
        back = all("Sales User" not in _session_perms(dt) for dt in ("POS Opening Entry", "POS Closing Entry"))
    finally:
        for _ in range(4):
            try:
                ss.setup_session_permissions()
                break
            except Exception as e:
                print("re-apply failed, retrying:", repr(e)[:80]); time.sleep(6)
    again = all(_session_perms(dt).get("Sales User") == SESSION_ON for dt in ("POS Opening Entry", "POS Closing Entry"))
    check("undo (permission reset) takes the counter rights away from Sales User again; applying again gives them back", back and again, f"back {back} again {again}")


RECEIPT_COLS = ["item_code", "custom_generic_name", "custom_batch_code", "custom_expiry_date", "uom", "custom_paid_qty", "custom_bonus_qty", "custom_bill_rate", "amount", "warehouse"]  # the user's own list, 2026-12-04 (MRP and Unit moved to the row pop-up)


def _list_cols(dt):
    fields = next(d for d in erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": dt})["docs"] if d["name"] == dt)["fields"]
    return [f["fieldname"] for f in fields if f.get("in_list_view")], {f["fieldname"]: f for f in fields}


def test_mrp_column_on_receipt_after_the_rate():
    erp.login()
    cols, f = _list_cols("Purchase Receipt Item")
    ok = (cols == RECEIPT_COLS and len(cols) == 10 and f["custom_bill_rate"].get("label") == "Rate" and f["warehouse"].get("label") == "Warehouse" and f["custom_bonus_qty"].get("label") == "Bonus qty"
          and f["custom_mrp_strip"].get("label") == "MRP per unit bought" and not f["custom_mrp_strip"].get("read_only") and not f["custom_mrp_strip"].get("hidden") and not f["uom"].get("hidden") and not f["custom_shelf_no"].get("hidden"))
    check("receipt table: 10 columns (Product Name, Generic Name, Batch no., Expiry date, Unit, Purchase qty, Bonus qty, Rate, Amount, Warehouse); MRP per unit bought (still editable) and Shelf no. are in the row pop-up, not hidden", ok, str(cols))


INVOICE_COLS = ["item_code", "custom_generic_name", "custom_batch_code", "custom_expiry_date", "uom", "custom_paid_qty", "custom_bonus_qty", "custom_bill_rate", "amount"]
ORDER_COLS = ["item_code", "custom_generic_name", "uom", "qty", "rate", "amount", "manufacturer"]


def test_mrp_column_on_invoice_read_only_and_not_on_order():
    erp.login()
    cols, f = _list_cols("Purchase Invoice Item")
    pcols, _ = _list_cols("Purchase Order Item")
    ok = (cols == INVOICE_COLS and f["custom_mrp_strip"].get("read_only") == 1 and not f["custom_mrp_strip"].get("hidden") and "custom_mrp_strip" not in pcols
          and sorted(pcols) == sorted(ORDER_COLS))
    check("invoice table: 9 columns (Product Name, Generic Name, Batch no., Expiry date, Unit, Purchase qty, Bonus qty, Rate, Amount); the MRP is a read-only field in the row pop-up, not a column; the order table has 7 columns plus none of MRP, Required By, Target Warehouse", ok, f"{cols} / order {pcols}")


UNIT_FIRST = [("Purchase Order Item", "qty"), ("Purchase Receipt Item", "custom_paid_qty"), ("Purchase Invoice Item", "custom_paid_qty"),
              ("Sales Invoice Item", "qty"), ("Delivery Note Item", "qty")]  # the Unit column comes before the first quantity column
UNIT_UNTOUCHED = ["Sales Order Item", "Quotation Item", "POS Invoice Item"]  # no Unit column today, not part of the change


def test_unit_before_qty_in_every_item_table():
    erp.login()
    out, ok = {}, True
    for dt, first_qty in UNIT_FIRST:
        cols, f = _list_cols(dt)
        good = "uom" in cols and first_qty in cols and cols.index("uom") == cols.index(first_qty) - 1 and f["uom"].get("label") == "Unit"
        out[dt] = (good, cols)
        ok = ok and good
    left = {dt: erp.doc("Property Setter", f"{dt}-main-field_order").get("data") is not None for dt in UNIT_UNTOUCHED}
    check("Unit column sits right before the quantity column (header 'Unit') on order, receipt, invoice, sales invoice and delivery note; sales order, quotation and POS items are left alone",
          ok and not any(left.values()), str({k: v[0] for k, v in out.items()}) + str(left) + " " + str([v[1] for v in out.values() if not v[0]]))


def test_unit_before_qty_undo_and_redo():
    import tempfile, setup_units
    erp.login()
    names = lambda dt: sorted(f["fieldname"] for f in next(d for d in erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": dt})["docs"] if d["name"] == dt)["fields"])
    before = {dt: names(dt) for dt, _ in UNIT_FIRST}
    m = ss._load()
    mine = [e for e in m["created"] if e[0] == "Property Setter" and e[1] in [f"{dt}-main-field_order" for dt, _ in UNIT_FIRST]]
    tmp = os.path.join(tempfile.mkdtemp(), "m.json")
    json.dump({"created": mine, "restore": []}, open(tmp, "w"))
    try:
        subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "undo_selling.py")], check=True, capture_output=True, env={**os.environ, "SELLING_MANIFEST": tmp})
        undone = {dt: _list_cols(dt)[0] for dt, _ in UNIT_FIRST}
        back = len(mine) == len(UNIT_FIRST) and all(c.index("uom") > c.index(q) for (dt, q), c in zip(UNIT_FIRST, undone.values()))
        same_fields = {dt: names(dt) for dt, _ in UNIT_FIRST} == before
    finally:
        for _ in range(4):
            try:
                setup_units.setup_unit_before_qty()
                setup_units.setup_unit_before_qty()  # a second run changes nothing
                break
            except Exception as e:
                print("re-apply failed, retrying:", repr(e)[:80]); time.sleep(6)
    again = {dt: _list_cols(dt)[0] for dt, _ in UNIT_FIRST}
    redo = all(c.index("uom") == c.index(q) - 1 for (dt, q), c in zip(UNIT_FIRST, again.values()))
    check("undo puts the old column order back (Unit after the quantity), no field is lost in the row pop-up; applying again, twice in a row, gives Unit-first again and the same fields",
          back and same_fields and redo and {dt: names(dt) for dt, _ in UNIT_FIRST} == before, f"mine={len(mine)} back={back} fields={same_fields} redo={redo}")


def test_unit_and_qty_headers():
    erp.login()
    out = {}
    for dt in ("Purchase Order Item", "Purchase Receipt Item", "Purchase Invoice Item"):
        _, f = _list_cols(dt)
        out[dt] = f["uom"].get("label")
    _, fo = _list_cols("Purchase Order Item")
    check("the unit header reads 'Unit' on the order, receipt and invoice tables; the order's quantity header reads 'Qty'", set(out.values()) == {"Unit"} and fo["qty"].get("label") == "Qty", f"{out} qty={fo['qty'].get('label')}")


def test_mrp_typed_on_receipt_reaches_invoice_price_unchanged():
    erp.login()
    pr = erp.get("Purchase Receipt", fields=["name"], filters=[["remarks", "=", "TEST-unit-recv-E2-box"], ["docstatus", "=", 1]])["data"][0]["name"]
    row = erp.doc("Purchase Receipt", pr)["data"]["items"][0]
    m = erp.call("POST", "/api/method/erpnext.stock.doctype.purchase_receipt.purchase_receipt.make_purchase_invoice", {"source_name": pr}).get("message", {})
    inv_row = (m.get("items") or [{}])[0]
    price = erp.get("Item Price", fields=["price_list_rate"], filters=[["item_code", "=", UMED], ["price_list", "=", "Standard Selling"]])["data"]
    check("the MRP typed on the receipt row (1000 per Box) is the figure on the invoice row made from it, and the selling price is unchanged (10 per piece)",
          row.get("custom_mrp_strip") == 1000 and inv_row.get("custom_mrp_strip") == 1000 and price and price[0]["price_list_rate"] == 10, f"{row.get('custom_mrp_strip')} {inv_row.get('custom_mrp_strip')} {price}")


def test_mrp_columns_undo_and_redo():
    import tempfile, setup_units
    erp.login()
    m = ss._load()
    created = [e for e in m["created"] if e[0] == "Property Setter" and e[1] == "Purchase Receipt Item-warehouse-in_list_view"]
    rest = [e for e in m["restore"] if (e[0] == "Custom Field" and "custom_mrp" in e[1] and e[2] in ("insert_after", "in_list_view", "read_only")) or (e[0] == "Property Setter" and e[1] == "Purchase Receipt Item-conversion_factor-in_list_view")]
    tmp = os.path.join(tempfile.mkdtemp(), "m.json")
    json.dump({"created": created, "restore": rest}, open(tmp, "w"))
    try:
        subprocess.run([sys.executable, "-I", os.path.join(os.path.dirname(os.path.abspath(__file__)), "undo_selling.py")], check=True, capture_output=True, env={**os.environ, "SELLING_MANIFEST": tmp})
        pc, _ = _list_cols("Purchase Receipt Item")
        ic, f = _list_cols("Purchase Invoice Item")
        back = ("custom_mrp_strip" not in pc and "amount" in pc and "warehouse" in pc and "conversion_factor" in pc and "custom_mrp_strip" not in ic and not f["custom_mrp_strip"].get("read_only"))
        detail = f"receipt {pc}, invoice has MRP {'custom_mrp_strip' in ic}"
    finally:
        for _ in range(4):
            try:
                setup_units.setup_mrp_columns()
                break
            except Exception as e:
                print("re-apply failed, retrying:", repr(e)[:80]); time.sleep(6)
    pc2, _ = _list_cols("Purchase Receipt Item")
    again = pc2 == RECEIPT_COLS
    check("undo puts the old receipt and invoice columns back (the receipt columns without MRP); applying again gives the new ones", back and again, detail)


def test_pos_patch_controls_have_fieldnames():
    try:
        t = pp.served_text()
    except Exception as e:
        t = ""
    ok = 'fieldname:"zk_remark"' in t and 'fieldname:"zk_doctor"' in t and pp.MARKER in t
    check("the POS patch gives its two boxes (Remark, Prescribed by) a fieldname, so Frappe's tooltip text is not 'undefined' on the payment screen (served bundle, marker v2 kept)", ok, "" if ok else "run: python3 -I scripts/pos_patch/build_patch.py")


def test_no_secret_values_in_files():
    """Task 23: the passwords are read from environment variables (local defaults in the untracked .env), never written in a file that goes to the repo."""
    import re
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    skip_dirs = {"temp-ss", "node_modules", ".git", "__pycache__", "frappe_docker"}
    bad = []
    pats = [re.compile(r"TestShop" + r"2026ok"), re.compile(r"""["']pwd["']\s*:\s*["']admin["']"""), re.compile(r"(?i)password[\"'`]?\s*[:=]\s*[\"'`]?admin\b"),
            re.compile(r"Administrator\s*/\s*`?admin\b"), re.compile(r"--(?:admin|db-root)-pass" + r"word=admin"), re.compile(r"pwd=[\"']admin[\"']")]
    for k in ("SHOP_NAME", "SHOP_ADDRESS", "SHOP_DDA", "SHOP_PAN", "SHOP_PHONE"):
        if erp.setting(k):
            pats.append(re.compile(re.escape(erp.setting(k))))
    for dp, dn, fn in os.walk(root):
        dn[:] = [d for d in dn if d not in skip_dirs]
        for f in fn:
            if f in (".env",) or f.endswith((".png", ".pyc", ".svg", ".ico", ".lock", ".gz", ".sql", ".tar", ".woff2")):
                continue
            path = os.path.join(dp, f)
            try:
                t = open(path, encoding="utf-8").read()
            except Exception:
                continue
            for pt in pats:
                if pt.search(t):
                    bad.append(os.path.relpath(path, root)); break
    pwd = open(os.path.join(root, "frappe_docker", "pwd.yml"), encoding="utf-8").read()
    pwd_bad = [ln.strip()[:60] for ln in pwd.split("\n") if re.search(r"(?i)pass" + r"word[:=]\s*admin\b|(?:admin|db-root)-pass" + r"word=admin\b", ln)]
    check("no password value is written in any file that goes to the repo (the test and admin passwords come from environment variables, local defaults in the untracked .env; pwd.yml takes the database password from the environment)",
          not bad and not pwd_bad, f"files {sorted(set(bad))} pwd.yml {pwd_bad}")


def wait_for_erp():
    for _ in range(60):
        try:
            if erp.call("GET", "/api/method/ping").get("message") == "pong":
                return
        except Exception:
            pass
        time.sleep(3)


def run(fn):
    try:
        fn()
    except Exception as e:  # a crashing test counts as a failure, the rest still run
        check(fn.__name__, False, "crashed: " + repr(e)[:160])


def test_product_name_not_item_code_shown():
    here = os.path.dirname(os.path.abspath(__file__))
    bill = open(os.path.join(here, "print", "sales_bill.html"), encoding="utf-8").read()
    check("the bill prints the Product Name (row.item_name) and never the Item Code", "row.item_name" in bill and "{{ row.item_code" not in bill, "")
    js = open(os.path.join(APP_DIR, "zunkiree_pharma/public/js/brand.js"), encoding="utf-8").read()
    check("brand.js overrides the Item link formatter so grids show the name only", 'link_formatters.Item = itemName' in js and "doc.item_name" in js, "")


def test_bill_particular_product_name_and_generic():
    erp.login()
    med, plain = bill_draft(100, item="TEST-UNIT-POS"), bill_draft(100)
    try:
        a, b = bill_text(med).split("\n"), bill_text(plain).split("\n")
    finally:
        drop(med); drop(plain)
    i = next((k for k, ln in enumerate(a) if ln.startswith("1. ")), -1)
    j = next((k for k, ln in enumerate(b) if ln.startswith("1. ")), -1)
    two = i >= 0 and a[i] == "1. TEST-UNIT-POS" and a[i + 1].startswith("TEST-UNIT-POS 5 mg")
    one = j >= 0 and b[j].startswith("1. TEST-PARA-500") and "TEST Paracetamol" not in "\n".join(b[j:j + 2])
    check("bill Particular: Product Name, then the Generic Name on a second line only when it exists and differs", two and one, f"medicine: {a[i:i + 2] if i >= 0 else a[:3]}; plain: {b[j:j + 2] if j >= 0 else b[:3]}")


def test_bs_on_sales_invoice_and_pos():
    erp.login()
    made = []
    try:
        n = bill_draft(100)  # a POS-style invoice made by the API with NO B.S. value sent
        made.append(n)
        d = erp.doc("Sales Invoice", n)["data"]
        want = _bs_text(d["posting_date"])
        check("a POS invoice saved without any B.S value gets its B.S. date from the posting date", want and d.get("custom_bs_date") == want, f"{d['posting_date']} -> {d.get('custom_bs_date')!r} want {want!r}")
        r = erp.update("Sales Invoice", n, {"custom_bs_date": "2083/09/10"})
        check("without 'Edit Posting Date' ERPNext keeps the posting date at today, so a typed B.S. date cannot move it: the B.S. text shows today's date",
              "data" in r and r["data"].get("custom_bs_date") == _bs_text(r["data"]["posting_date"]) and str(r["data"]["posting_date"]) == str(d["posting_date"]), str(r.get("msg", r.get("data", {}).get("posting_date")))[:100])
        e = bill_draft(100, posting_date=str(d["posting_date"]))  # 'Edit Posting Date' ticked
        made.append(e)
        r = erp.update("Sales Invoice", e, {"custom_bs_date": "2083/09/10"})
        check("with 'Edit Posting Date' ticked, typing only the B.S. date moves the posting date (2083/09/10 = 2026-12-25)", "data" in r and str(r["data"]["posting_date"]) == "2026-12-25", str(r.get("msg", r.get("data", {}).get("posting_date")))[:100])
        late = bill_draft(100, posting_date="2028-05-10")
        made.append(late)
        dl = erp.doc("Sales Invoice", late)["data"]
        check("a POS invoice dated 10 May 2028 (after the verified B.S. table) saves with a blank B.S. field", dl["posting_date"] == "2028-05-10" and not dl.get("custom_bs_date"), str(dl.get("custom_bs_date")))
    finally:
        for n in made:
            drop(n)


def _bs_text(iso):
    import importlib, sys as _s
    _s.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "branding_app", "zunkiree_pharma"))
    import zunkiree_pharma.bs_dates as b
    return b.ad_to_bs(iso)


def _main():
    wait_for_erp()
    erp.login()
    for t in [test_run_lock, test_queue_workers_running, test_patch_marker_served, test_patch_mounted_both_containers, test_patch_missing_fails, test_patch_survives_recreate,
              test_patch_text_is_small_and_built_from_original, test_remark_saved_on_pos_invoice, test_pos_unpaid_sale_saved,
              test_vat_inside_s1, test_latest_mrp_rule_pure, test_price_from_latest_receipt, test_hand_set_price_replaced_by_newer_mrp,
              test_older_dated_receipt_does_not_change_price, test_zero_mrp_changes_nothing, test_price_rule_logic_node, test_price_client_script_and_roles,
              test_older_batch_higher_mrp_warns, test_vat_undo_restores, test_sale_at_item_price_total_equals_mrp,
              test_customer_company_fields, test_company_fields_in_pos_quick_entry, test_company_customer_saves_details, test_walkin_customer,
              test_pos_profile_defaults_to_walkin, test_walkin_cash_sale, test_walkin_default_undo_restores_old_default,
              test_customer_type_default_individual, test_credit_defaults_on_company, test_credit_manager_role_has_no_users,
              test_credit_controller_is_credit_manager, test_credit_fields_need_credit_manager, test_credit_manager_role_controls_limit,
              test_credit_blocked_over_limit, test_credit_s3_unpaid_saved_then_paid, test_walkin_credit_refused,
              test_credit_rule_logic_node, test_credit_rule_in_pos_patch_and_client_script, test_credit_undo_and_redo,
              test_doctor_doctype, test_doctor_nmc_in_quick_entry, test_doctor_permissions_no_delete_for_counter_staff, test_sales_user_can_create_doctor, test_prescribed_by_field, test_doctor_saved_on_pos_sale, test_doctor_blank_ok, test_patch_v2_has_doctor_box,
              test_return_policy_record, test_pos_profile_has_policy_and_branch, test_policy_on_sale,
              test_print_can_show_owner_full_name,
              test_bs_table_file, test_bs_table_runway, test_bs_macros_in_sync, test_bs_dates_render, test_bs_every_day_matches_reference, test_amount_in_words,
              test_bill_print_format_installed, test_bill_s1_totals_and_words, test_bill_rounding_row, test_bill_names_not_codes,
              test_bill_walkin_has_no_customer_lines_real_customer_has, test_bill_doctor_and_remark_only_when_set, test_bill_fixed_lines_and_policy,
              test_bill_dates_time_and_dispenser, test_bill_credit_rows_and_payment_mode, test_bill_header_from_company, test_bill_table_columns_and_monospace,
              test_bill_remark_above_policy, test_bill_discount_forces_signed_rounding, test_bill_twelve_items_one_page,
              test_bill_shows_batch_and_expiry, test_s2_earliest_expiry_batch_first,
              test_bill_policy_on_every_bill_even_without_stored_terms,
              test_brand_files, test_brand_settings_applied, test_help_menu_hidden, test_navigation_mode_untouched, test_brand_follows_the_file, test_branding_undo_and_redo,
              test_login_and_desk_splash_show_the_z, test_generated_desktop_icons_are_in_the_manifest, test_desktop_icon_undo_removes_listed_icon, test_home_page_has_no_erpnext_onboarding_card, test_counter_staff_land_on_the_pos,
              test_closing_entry_shortcut_in_selling_sidebar, test_logo_click_goes_to_the_users_home, test_site_opens_on_the_users_home_node, test_arrange_list_hides_the_hidden_rows, test_daily_routine_document, test_old_session_blocks_and_new_session_works, test_exactly_one_open_session,
              test_reports_exist_with_roles, test_report_medicines_without_price, test_report_mrp_drift, test_report_older_batch_dearer, test_report_credit_bill_without_phone,
              test_bill_pdf_and_page_breaks,
              test_sale_lowers_stock_once, test_credit_part_paid_and_bypass,
              test_tile_logo_svg_and_value, test_image_carries_the_new_logo, test_logo_png_served_and_used_as_favicon, test_app_files_and_baked_brand, test_rail_logo_css_js_use_the_tile_logo, test_get_apps_filter, test_branding_image_built,
              test_branding_override_file_valid, test_pdf_path_in_image, test_pos_bundle_unchanged_in_image,
              test_frappe_chrome_generator_starts_in_image, test_real_bill_pdf_from_new_image,
              test_apps_screen_only_ours, test_brand_values_from_file, test_get_pdf_live,
              test_rollback_compose_uses_original_image, test_tile_label_css_lets_the_name_wrap,
              test_no_onboarding_cards_or_tutorial_videos, test_no_tutorial_widgets_on_screens, test_flow_hidden_from_the_navigation_bar, test_flow_button_rule_in_branding_app, test_new_image_carries_the_new_rules_and_z,
              test_manufacturing_hidden_from_the_dock, test_manufacturer_list_one_click_from_stock_and_buying, test_item_form_manufacturing_tab_hidden_manufacturer_kept,
              test_manufacturing_hide_undo_and_redo,
              test_manufacturer_quick_entry, test_manufacturer_permissions, test_manufacturer_access_undo_and_redo,
              test_unit_piece_and_whole_numbers, test_unit_stock_settings, test_unit_test_items_and_untouched_items, test_unit_dropdown_lists_only_the_items_units,
              test_unit_rules_logic_node, test_unit_scripts_installed, test_unit_grid_columns_show_unit_and_factor, test_unit_report_lists_rows_with_missing_unit,
              test_unit_legacy_field_hidden, test_unit_receipts_convert_and_price_follows, test_unit_pos_lists_item_in_strip_with_strip_price,
              test_unit_strip_sale_vat_stock_and_earliest_expiry, test_unit_stock_check_across_units, test_unit_bill_strip_two_batches_box_mixed_and_piece_only,
              test_unit_boxes_fields_on_details_tab, test_unit_boxes_rule_logic_node, test_unit_boxes_script_installed, test_purchase_checks_logic_node, test_purchase_checks_scripts_behave, test_missing_details_report, test_unit_boxes_item_without_numbers_still_saves,
              test_unit_liquid_units_exist_and_whole, test_unit_liquid_item_receives_in_carton_sells_a_bottle,
              test_unit_undo_and_redo, test_report_counter_staff_not_on_the_pos_profile,
              test_sales_user_may_open_and_close_the_counter, test_session_permissions_undo_and_redo,
              test_mrp_column_on_receipt_after_the_rate, test_mrp_column_on_invoice_read_only_and_not_on_order, test_unit_and_qty_headers, test_unit_before_qty_in_every_item_table, test_unit_before_qty_undo_and_redo, test_mrp_typed_on_receipt_reaches_invoice_price_unchanged,
              test_mrp_columns_undo_and_redo, test_pos_patch_controls_have_fieldnames, test_product_name_not_item_code_shown, test_bill_particular_product_name_and_generic, test_bs_on_sales_invoice_and_pos, test_no_secret_values_in_files]:
        run(t)
    print(f"\n{sum(RESULTS)}/{len(RESULTS)} passed")
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == "__main__":
    with runlock.hold("verify_selling"):
        _main()


def test_docs_links_removed():
    js = open(os.path.join(APP_DIR, "zunkiree_pharma/public/js/brand.js"), encoding="utf-8").read()
    css = open(os.path.join(APP_DIR, "zunkiree_pharma/public/css/brand.css"), encoding="utf-8").read()
    hosts = ["docs.frappe.io", "docs.erpnext.com", "frappe.io", "erpnext.com"]
    check("links to ERPNext/Frappe documentation (e.g. the 'Learn more' on the Item UOM section) are removed from the page by brand.js and hidden by brand.css",
          all(h in js and h in css for h in hosts) and "MutationObserver" in js, "")
