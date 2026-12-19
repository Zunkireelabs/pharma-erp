"""Re-runnable setup for the selling build. Every record made / setting changed is logged in selling_manifest.json."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp
import tenant as T

DEFAULT_MANIFEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "selling_manifest.json")
CREDIT = {"limit": 500, "days": 30}  # default credit limit (Rs) and credit period (days) for every customer; edit here, re-run setup_selling.py
CREDIT_TEMPLATE = T.PREFIX + "Credit 30 days"
CS_NAME = T.PREFIX + "Sales Invoice credit needs phone"
PRICE_CS_NAME = T.PREFIX + "Purchase Receipt selling price"
POLICY = T.PREFIX + "Return Policy"
REPORTS = [T.PREFIX + n for n in ("Medicines with no selling price", "MRP drift", "MRP mismatch (older batch dearer)", "Credit bills, customer has no phone")]
DDA, PAN, PHONE = ("TEST-DDA-0000", "TEST-PAN-000000000", "+977-0000000000") if T.DEMO else (None, None, None)  # placeholders until the shop gives the real numbers
TAX_TEMPLATE = f"Nepal Tax - {T.ABBR}"
PROFILE = T.PREFIX + "Counter-1"
COMPANY = T.COMPANY


def _path():
    return os.environ.get("SELLING_MANIFEST", DEFAULT_MANIFEST)


def _load():
    with open(_path()) as f:
        return json.load(f)


def _save(m):
    with open(_path(), "w") as f:
        json.dump(m, f, indent=1)


def manifest_add(doctype: str, name: str) -> None:
    m = _load()
    if [doctype, name] not in m["created"]:
        m["created"].append([doctype, name])
        _save(m)


def manifest_forget(doctype: str, name: str) -> None:
    m = _load()
    m["created"] = [e for e in m["created"] if e != [doctype, name]]
    _save(m)


def manifest_restore(doctype: str, name: str, field: str, old_value) -> None:
    """Remember the value a setting had BEFORE we changed it (only the first time); undo_selling.py puts it back."""
    m = _load()
    m.setdefault("restore", [])
    if not any(e[:3] == [doctype, name, field] for e in m["restore"]):
        m["restore"].append([doctype, name, field, old_value])
        _save(m)


def ensure_doc(doctype: str, name: str, body: dict) -> None:
    if erp.doc(doctype, name).get("data"):
        r = erp.update(doctype, name, body)
    else:
        r = erp.create(doctype, {**body, "name": name})
    assert "_error" not in r, r
    manifest_add(doctype, name)


def setup_vat_inside() -> None:
    """MRP includes VAT: the sales tax row is 'Included in Print Rate' (net = price / 1.13, VAT = price - net).
    The setting lives on the tax template row; the POS Profile only names the template (taxes_and_charges)."""
    t = erp.doc("Sales Taxes and Charges Template", TAX_TEMPLATE)["data"]
    manifest_restore("Sales Taxes and Charges Template", TAX_TEMPLATE, "taxes", t["taxes"])
    rows = [{**r, "included_in_print_rate": 1} for r in t["taxes"]]
    r = erp.update("Sales Taxes and Charges Template", TAX_TEMPLATE, {"taxes": rows})
    assert "_error" not in r, r


PRICE_LIST = "Standard Selling"


def _ts(r):
    """Sort key of a receipt row: posting date, posting time (ERPNext stores it unpadded, e.g. '0:08:0.7'), then creation."""
    h, m, s = (str(r["posting_time"]).split(":") + ["0", "0"])[:3]
    return (str(r["posting_date"]), int(h), int(m), float(s), str(r["creation"]))


def latest_mrp_prices(rows):
    """rows: receipt rows (item_code, batch_no, custom_mrp_piece, posting_date, posting_time, creation).
    Returns {item_code: row} where row = the most recently received row that has an MRP (> 0). Items without MRP are left out."""
    best = {}
    for r in rows:
        if not (r.get("custom_mrp_piece") or 0) > 0:
            continue
        if r["item_code"] not in best or _ts(r) > _ts(best[r["item_code"]]):
            best[r["item_code"]] = r
    return best


def receipt_rows():
    """Submitted, non-return Purchase Receipt rows with the receipt's posting date/time joined in."""
    rows = erp.get("Purchase Receipt Item", fields=["item_code", "batch_no", "custom_mrp_piece", "parent", "creation"],
                   filters=[["docstatus", "=", 1]], parent="Purchase Receipt", limit_page_length=100000)["data"]
    heads = {h["name"]: h for h in erp.get("Purchase Receipt", fields=["name", "posting_date", "posting_time", "is_return"],
                                           filters=[["docstatus", "=", 1], ["is_return", "=", 0]], limit_page_length=100000)["data"]}
    return [{**r, "posting_date": heads[r["parent"]]["posting_date"], "posting_time": heads[r["parent"]]["posting_time"]}
            for r in rows if r["parent"] in heads]


def setup_selling_prices() -> dict:
    """Catch-up tool (receipts made by API, or before the Client Script existed). The Standard Selling price of an item becomes the
    custom_mrp_piece of its most recently received batch (newest posting date/time; returns, cancelled receipts and MRP 0 are ignored).
    User's decision: the price FOLLOWS the newest receipt MRP, so an existing price, even a hand-set one, IS replaced; its old value is
    kept in the manifest (restore) the first time, so undo puts it back. A price this build created itself is simply deleted by undo.
    Returns {item_code: price} of the prices written by this run (nothing when nothing changed). Re-runnable."""
    done = {}
    for item, r in latest_mrp_prices(receipt_rows()).items():
        price = r["custom_mrp_piece"]
        ex = erp.get("Item Price", fields=["name", "price_list_rate"], filters=[["item_code", "=", item], ["price_list", "=", PRICE_LIST]])["data"]
        if ex:
            if ex[0]["price_list_rate"] == price:
                continue
            if ["Item Price", ex[0]["name"]] not in _load()["created"]:
                manifest_restore("Item Price", ex[0]["name"], "price_list_rate", ex[0]["price_list_rate"])
            res = erp.update("Item Price", ex[0]["name"], {"price_list_rate": price})
        else:
            res = erp.create("Item Price", {"item_code": item, "price_list": PRICE_LIST, "price_list_rate": price, "selling": 1, "currency": "NPR"})
            if "_error" not in res:
                manifest_add("Item Price", res["data"]["name"])
        assert "_error" not in res, res
        done[item] = price
    return done


def setup_price_permissions() -> None:
    """The Client Script below writes Item Price as the person who submits the receipt. Minimum: read/write/create on Item Price for exactly
    the roles that may submit a Purchase Receipt (Stock User, Purchase User, Stock Manager). Undo = reset Item Price permissions."""
    have = _perms("Item Price")
    for role in ("Stock User", "Purchase User", "Stock Manager"):
        if (role, 0) not in have:
            _perm("add", parent="Item Price", role=role, permlevel=0)
        for ptype in ("read", "write", "create"):
            _perm("update", doctype="Item Price", role=role, permlevel=0, ptype=ptype, value=1)
    m = _load()
    m.setdefault("reset_perms", [])
    if "Item Price" not in m["reset_perms"]:
        m["reset_perms"].append("Item Price")
        _save(m)


PRICE_CS_TAIL = """
frappe.ui.form.on("Purchase Receipt", {
  on_submit(frm) { zkFollowMrp(frm); }
});
function zkCall(method, args) { return frappe.call({method: method, args: args}).then(r => r.message); }
async function zkFollowMrp(frm) {
  if (frm.doc.is_return) return;
  const mine = zkTs(frm.doc.posting_date, frm.doc.posting_time), best = {};
  (frm.doc.items || []).forEach(r => { const p = zkPriceFor(frm.doc.is_return, r.custom_mrp_piece); if (p) best[r.item_code] = p; });
  for (const item of Object.keys(best)) {
    const rows = await zkCall("frappe.client.get_list", {doctype: "Purchase Receipt Item", parent: "Purchase Receipt", fields: ["parent"],
      filters: [["item_code", "=", item], ["docstatus", "=", 1], ["custom_mrp_piece", ">", 0], ["parent", "!=", frm.doc.name]], limit_page_length: 0}) || [];
    const names = [...new Set(rows.map(x => x.parent))];
    let others = [];
    if (names.length) {
      const heads = await zkCall("frappe.client.get_list", {doctype: "Purchase Receipt", fields: ["posting_date", "posting_time"],
        filters: [["name", "in", names], ["is_return", "=", 0], ["docstatus", "=", 1]], limit_page_length: 0}) || [];
      others = heads.map(h => zkTs(h.posting_date, h.posting_time));
    }
    if (!zkIsNewest(mine, others)) continue;
    const ex = await zkCall("frappe.client.get_list", {doctype: "Item Price", fields: ["name"], filters: [["item_code", "=", item], ["price_list", "=", "Standard Selling"]], limit_page_length: 1}) || [];
    if (ex.length) await zkCall("frappe.client.set_value", {doctype: "Item Price", name: ex[0].name, fieldname: "price_list_rate", value: best[item]});
    else await zkCall("frappe.client.insert", {doc: {doctype: "Item Price", item_code: item, price_list: "Standard Selling", price_list_rate: best[item], selling: 1, currency: "NPR"}});
    frappe.show_alert({message: __("Selling price of {0} is now {1}", [item, best[item]]), indicator: "green"});
  }
}
"""


def setup_price_client_script() -> None:
    """Browser: when a Purchase Receipt is submitted, each medicine with an MRP gets that MRP as its Standard Selling price, if this receipt
    is the newest for the medicine (rule text = scripts/price_rule.js, tested with Node)."""
    rule = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "price_rule.js"), encoding="utf-8").read().strip()
    ensure_doc("Client Script", PRICE_CS_NAME, {"dt": "Purchase Receipt", "view": "Form", "enabled": 1, "script": rule + "\n" + PRICE_CS_TAIL})


def mrp_warnings():
    """Older batches still in stock whose MRP is higher than the item's current selling price (the price follows the newest batch).
    Returns [(item, batch, batch_mrp, price, qty_left)]. Task 10's report shows the same list."""
    rows = receipt_rows()
    best = latest_mrp_prices(rows)
    out = []
    for r in rows:
        b = best.get(r["item_code"])
        if not b or not r.get("batch_no") or r["batch_no"] == b.get("batch_no"):
            continue
        if (r.get("custom_mrp_piece") or 0) > b["custom_mrp_piece"]:
            qty = (erp.doc("Batch", r["batch_no"]).get("data") or {}).get("batch_qty") or 0
            if qty > 0:
                out.append((r["item_code"], r["batch_no"], r["custom_mrp_piece"], b["custom_mrp_piece"], qty))
    return sorted(set(out))


def ensure_custom_field(doctype: str, fieldname: str, **props) -> None:
    name = f"{doctype}-{fieldname}"
    if erp.doc("Custom Field", name).get("data"):
        r = erp.update("Custom Field", name, props)
    else:
        r = erp.create("Custom Field", {"dt": doctype, "fieldname": fieldname, **props})
    assert "_error" not in r, r
    manifest_add("Custom Field", name)


def setup_customer_fields() -> None:
    """Company customers carry a contact person and a PAN/VAT number; individuals do not see them. Both optional here:
    Task 4 requires full details only when a sale is on credit. (ERPNext's own 'Tax ID' field is left alone.)"""
    show = 'eval:doc.customer_type=="Company"'
    ensure_custom_field("Customer", "custom_contact_person", fieldtype="Data", label="Contact person", insert_after="customer_type", depends_on=show, allow_in_quick_entry=1)
    ensure_custom_field("Customer", "custom_pan_vat", fieldtype="Data", label="PAN/VAT no.", insert_after="custom_contact_person", depends_on=show, allow_in_quick_entry=1)


def setup_walkin() -> None:
    """One default customer 'Walk-in' for cash sales; the POS profile uses it when staff pick nobody (old default kept for undo)."""
    if not erp.doc("Customer", "Walk-in").get("data"):
        r = erp.create("Customer", {"customer_name": "Walk-in", "customer_type": "Individual", "customer_group": "Individual", "territory": "Nepal"})
        assert "_error" not in r, r
    manifest_add("Customer", "Walk-in")
    p = erp.doc("POS Profile", PROFILE)["data"]
    if p.get("customer") != "Walk-in":
        manifest_restore("POS Profile", PROFILE, "customer", p.get("customer"))
        r = erp.update("POS Profile", PROFILE, {"customer": "Walk-in"})
        assert "_error" not in r, r


CHECK_PROPS = ("hidden", "read_only", "in_list_view", "reqd")
PM = "/api/method/frappe.core.page.permission_manager.permission_manager."
SELLER = "test-seller@example.com"


def ensure_property(doctype: str, field: str, prop: str, value, ptype: str = "Data") -> None:
    name = f"{doctype}-{field or 'main'}-{prop}"
    body = {"doc_type": doctype, "doctype_or_field": "DocField" if field else "DocType", "field_name": field or None, "property": prop,
            "value": str(value), "property_type": "Check" if prop in CHECK_PROPS else ptype}
    if erp.doc("Property Setter", name).get("data"):
        r = erp.update("Property Setter", name, {"value": str(value)})
    else:
        r = erp.create("Property Setter", body)
    assert "_error" not in r, r
    manifest_add("Property Setter", name)


def _perm(method: str, **args):
    r = erp.call("POST", PM + method, args)
    assert "_error" not in r, r
    return r


def _perms(doctype):
    return {(x["role"], x.get("permlevel", 0)): x for x in erp.call("GET", PM + "get_permissions", params={"doctype": doctype}).get("message", [])}


SESSION_ON = ("read", "write", "create", "submit", "print", "report")
SESSION_PTYPES = ("read", "write", "create", "delete", "submit", "cancel", "amend", "report", "export", "import", "print", "email", "share")


def setup_session_permissions() -> None:
    """The user's decision (2026-12-03): counter staff (Sales User) open and close the counter themselves. Custom DocPerm for Sales User on
    POS Opening Entry and POS Closing Entry, EVERY permission type written (a missing one counts as ON): read, write, create, submit, print, report;
    never cancel, delete, amend, export, import, email or share. Sales Manager and System Manager keep ERPNext's own rows. Undo = reset to standard."""
    for dt in ("POS Opening Entry", "POS Closing Entry"):
        if ("Sales User", 0) not in _perms(dt):
            _perm("add", parent=dt, role="Sales User", permlevel=0)
        for ptype in SESSION_PTYPES:
            _perm("update", doctype=dt, role="Sales User", permlevel=0, ptype=ptype, value=1 if ptype in SESSION_ON else 0)
    m = _load()
    m.setdefault("reset_perms", [])
    for dt in ("POS Opening Entry", "POS Closing Entry"):
        if dt not in m["reset_perms"]:
            m["reset_perms"].append(dt)
    _save(m)


def setup_customer_type_default() -> None:
    """Retail shop: a new customer is an Individual unless staff pick Company (recorded Property Setter; undo deletes it)."""
    ensure_property("Customer", "customer_type", "default", "Individual", "Text")


def setup_credit_role_and_controller() -> None:
    """Role 'Credit Manager' (nobody holds it at the start; the admin adds it on a user). It is the role ERPNext lets go over a credit
    limit (Accounts Settings 'credit controller'); Administrator holds every role, so Administrator can too."""
    ensure_doc("Role", "Credit Manager", {"role_name": "Credit Manager", "desk_access": 1})
    cur = erp.doc("Accounts Settings", "Accounts Settings")["data"].get("credit_controller")
    if cur != "Credit Manager":
        manifest_restore("Accounts Settings", "Accounts Settings", "credit_controller", cur)
        r = erp.update("Accounts Settings", "Accounts Settings", {"credit_controller": "Credit Manager"})
        assert "_error" not in r, r


def setup_credit_defaults() -> None:
    """Company default credit limit and default credit period (payment terms: pay within N days) from the CREDIT block."""
    ensure_doc("Payment Term", T.PREFIX + str(CREDIT["days"]) + " days", {"payment_term_name": T.PREFIX + str(CREDIT["days"]) + " days", "invoice_portion": 100,
               "due_date_based_on": "Day(s) after invoice date", "credit_days": CREDIT["days"]})
    ensure_doc("Payment Terms Template", CREDIT_TEMPLATE, {"template_name": CREDIT_TEMPLATE, "terms": [
        {"payment_term": T.PREFIX + str(CREDIT["days"]) + " days", "invoice_portion": 100, "due_date_based_on": "Day(s) after invoice date", "credit_days": CREDIT["days"]}]})
    c = erp.doc("Company", COMPANY)["data"]
    for field, new in (("credit_limit", CREDIT["limit"]), ("payment_terms", CREDIT_TEMPLATE)):
        if c.get(field) != new:
            manifest_restore("Company", COMPANY, field, c.get(field))
    r = erp.update("Company", COMPANY, {"credit_limit": CREDIT["limit"], "payment_terms": CREDIT_TEMPLATE})
    assert "_error" not in r, r


def setup_credit_permissions() -> None:
    """Credit limit / credit period fields move to permission level 1; at that level only Credit Manager may write (everyone who could
    read the form still reads them). Administrator is not limited by permissions."""
    for dt, fields in (("Customer", ("credit_limits", "payment_terms")), ("Company", ("credit_limit", "payment_terms"))):
        for f in fields:
            ensure_property(dt, f, "permlevel", 1, "Int")
        have = _perms(dt)
        readers = [role for (role, lvl), x in have.items() if lvl == 0 and x.get("read")]
        for role in readers + ["Credit Manager"]:
            if (role, 1) not in have:
                _perm("add", parent=dt, role=role, permlevel=1)
            _perm("update", doctype=dt, role=role, permlevel=1, ptype="read", value=1)
        _perm("update", doctype=dt, role="Credit Manager", permlevel=1, ptype="write", value=1)
        m = _load()
        m.setdefault("reset_perms", [])
        if dt not in m["reset_perms"]:
            m["reset_perms"].append(dt)
            _save(m)


def setup_credit_customers() -> None:
    """Walk-in: Rs 0.01 limit = cash only (ERPNext reads a limit of 0 as 'no limit', so a tiny limit is what refuses credit).
    TEST-Credit Co: limit 500 (scenario S3)."""
    for cust, limit in (("Walk-in", 0.01),) + ((("TEST-Credit Co", CREDIT["limit"]),) if T.DEMO else ()):
        r = erp.update("Customer", cust, {"credit_limits": [{"company": COMPANY, "credit_limit": limit}]})
        assert "_error" not in r, r


SALES_ONLY = "test-salesonly@example.com"


def setup_sales_only_user() -> None:
    """A user with ONLY the Sales User role (cannot submit receipts, so must not write prices); used by the tests."""
    roles = [{"role": "Sales User"}]
    if erp.doc("User", SALES_ONLY).get("data"):
        r = erp.update("User", SALES_ONLY, {"roles": roles})
    else:
        r = erp.create("User", {"email": SALES_ONLY, "first_name": "TEST SalesOnly", "send_welcome_email": 0, "new_password": erp.test_password(), "roles": roles})
    assert "_error" not in r, r
    manifest_add("User", SALES_ONLY)


def setup_no_phone_customer() -> None:
    """TEST-No Phone: a customer with no phone number, for checking that credit is refused for it."""
    if not erp.doc("Customer", "TEST-No Phone").get("data"):
        r = erp.create("Customer", {"customer_name": "TEST-No Phone", "customer_type": "Individual", "customer_group": "Individual", "territory": "Nepal"})
        assert "_error" not in r, r
    manifest_add("Customer", "TEST-No Phone")


def setup_seller() -> None:
    """A user who sells but may NOT go over a credit limit (the shop floor); used by the tests. Same password as the other test users."""
    roles = [{"role": r} for r in ("Sales User", "Accounts User", "Stock User")]
    if erp.doc("User", SELLER).get("data"):
        r = erp.update("User", SELLER, {"roles": roles})
    else:
        r = erp.create("User", {"email": SELLER, "first_name": "TEST Seller", "send_welcome_email": 0, "new_password": erp.test_password(), "roles": roles})
    assert "_error" not in r, r
    manifest_add("User", SELLER)


CS_SCRIPT_TAIL = """
frappe.ui.form.on("Sales Invoice", {
  refresh(frm) { zkLoadPhone(frm); },
  customer(frm) { zkLoadPhone(frm); },
  validate(frm) {
    if (frm.doc.is_return) return;
    const total = cint(frappe.sys_defaults.disable_rounded_total) ? frm.doc.grand_total : (frm.doc.rounded_total || frm.doc.grand_total);
    const unpaid = flt(total) - (frm.doc.is_pos ? flt(frm.doc.paid_amount) : 0);  // a normal (non-POS) invoice is on credit by nature
    if (frm.__zk_phone === undefined && frm.doc.customer && frm.doc.customer !== "Walk-in") return;  // phone not loaded yet
    const msg = zkCreditRefusal(frm.doc.customer, unpaid, frm.__zk_phone || "");
    if (msg) frappe.throw(__(msg));
  }
});
function zkLoadPhone(frm) {
  if (!frm.doc.customer || frm.doc.customer === "Walk-in") { frm.__zk_phone = ""; return; }
  frappe.db.get_value("Customer", frm.doc.customer, "mobile_no").then(r => { frm.__zk_phone = (r.message || {}).mobile_no || ""; });
}
"""


def setup_credit_client_script() -> None:
    """Desk Sales Invoice form: refuses saving a bill with something unpaid for Walk-in or a customer without phone (browser only)."""
    rule = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "pos_patch", "credit_rule.js"), encoding="utf-8").read().strip()
    ensure_doc("Client Script", CS_NAME, {"dt": "Sales Invoice", "view": "Form", "enabled": 1, "script": rule + "\n" + CS_SCRIPT_TAIL})


PERM_KEYS = ("read", "write", "create", "delete", "report", "export", "import", "print", "email", "share", "submit", "cancel", "amend")


def _doctor_perms():
    """Every permission written explicitly: ERPNext treats an omitted one as ON. Counter staff (Sales User) read, add and edit doctors but
    never delete; Accounts and Stock User only read; delete is for Sales Manager and System Manager."""
    def row(role, **on):
        return {"role": role, **{k: int(k in on) for k in PERM_KEYS}}
    return [row("Sales User", read=1, write=1, create=1, report=1, print=1, email=1),
            row("Sales Manager", read=1, write=1, create=1, delete=1, report=1, export=1, print=1, email=1, share=1),
            row("System Manager", read=1, write=1, create=1, delete=1, report=1, export=1, print=1, email=1, share=1),
            row("Accounts User", read=1, report=1, print=1), row("Stock User", read=1, report=1, print=1)]


def setup_doctor() -> None:
    """Doctor list for 'Prescribed by': a small custom DocType (name required, NMC number optional, quick entry on so staff can add a
    doctor from the POS) and an optional link field on Sales Invoice."""
    if not erp.doc("DocType", "Doctor").get("data"):
        r = erp.create("DocType", {"name": "Doctor", "module": "Selling", "custom": 1, "autoname": "field:doctor_name", "naming_rule": "By fieldname",
                       "quick_entry": 1, "title_field": "doctor_name", "search_fields": "nmc_no",
                       "fields": [{"fieldname": "doctor_name", "label": "Doctor name", "fieldtype": "Data", "reqd": 1, "unique": 1, "in_list_view": 1},
                                  {"fieldname": "nmc_no", "label": "NMC no.", "fieldtype": "Data", "in_list_view": 1, "allow_in_quick_entry": 1}],
                       "permissions": _doctor_perms()})
        assert "_error" not in r, r
    else:
        d = erp.doc("DocType", "Doctor")["data"]
        body = {}
        for f in d["fields"]:
            if f["fieldname"] == "nmc_no" and not f.get("allow_in_quick_entry"):
                f["allow_in_quick_entry"] = 1
                body["fields"] = d["fields"]
        have = {x["role"]: tuple(int(x.get(k) or 0) for k in PERM_KEYS) for x in d["permissions"]}
        want = {x["role"]: tuple(x[k] for k in PERM_KEYS) for x in _doctor_perms()}
        if have != want:
            body["permissions"] = _doctor_perms()
        if body:
            assert "_error" not in erp.update("DocType", "Doctor", body)
    manifest_add("DocType", "Doctor")
    ensure_custom_field("Sales Invoice", "custom_prescribed_by", fieldtype="Link", options="Doctor", label="Prescribed by", insert_after="customer_name", reqd=0)


POLICY_TEXT = ("<p>Return &amp; Refund Policy: The original bill is mandatory for all eligible returns or refunds within 15 days of purchase. "
               "Cold chain medicines are non-returnable and non-exchangeable.</p>")  # the user's own wording (docs/bill-reference-inventree.txt)
BRANCH = "Main Branch"


def setup_return_policy_and_branch() -> None:
    """One standard Return & Refund Policy (Terms and Conditions, edited in one place), used as the POS profile's default terms so every
    bill carries it, and a Branch name on the POS profile that the bill prints. Wording = the user's own, taken from their bill (docs/bill-reference-inventree.txt); changed in one place."""
    ensure_doc("Terms and Conditions", POLICY, {"title": POLICY, "selling": 1, "buying": 0, "terms": POLICY_TEXT})
    ensure_custom_field("POS Profile", "custom_branch_name", fieldtype="Data", label="Branch name (printed on the bill)", insert_after="company")
    p = erp.doc("POS Profile", PROFILE)["data"]
    if p.get("tc_name") != POLICY:
        manifest_restore("POS Profile", PROFILE, "tc_name", p.get("tc_name"))
    r = erp.update("POS Profile", PROFILE, {"tc_name": POLICY, "custom_branch_name": BRANCH})
    assert "_error" not in r, r


POS_ROUTE = "/desk/selling/point-of-sale"


def setup_staff_landing() -> None:
    """The Sales User role has NO home page of its own: it is the same for everyone who holds the role, so it also sent an admin or owner to POS.
    The landing is decided in brand.js instead (counter staff -> POS, everyone else -> Setup Home). Earlier builds set it to the POS route: clear it (old value kept)."""
    role = erp.doc("Role", "Sales User")["data"]
    if role.get("home_page"):
        manifest_restore("Role", "Sales User", "home_page", role.get("home_page"))
        r = erp.update("Role", "Sales User", {"home_page": ""})
        assert "_error" not in r, r


def setup_sidebar_shortcuts() -> None:
    """Selling sidebar: links to POS Opening Entry and POS Closing Entry, added as a Custom Sidebar layer (the standard sidebar is not edited)."""
    want = [("DocType", "POS Opening Entry"), ("DocType", "POS Closing Entry")]
    for r in erp.get("Custom Sidebar", fields=["name"], filters=[["module", "=", "Selling"]])["data"]:
        d = erp.doc("Custom Sidebar", r["name"])["data"]
        if all(w in [(i.get("link_type"), i.get("link_to")) for i in d["sidebar_items"]] for w in want):
            manifest_add("Custom Sidebar", r["name"])
            return
    r = erp.create("Custom Sidebar", {"module": "Selling", "user": "", "sidebar_items": [
        {"type": "Link", "label": t, "link_type": lt, "link_to": t} for lt, t in want]})
    assert "_error" not in r, r
    manifest_add("Custom Sidebar", r["data"]["name"])


REPORT_ROLES = ("Sales Manager", "Accounts Manager", "Accounts User", "Stock Manager", "Purchase Manager", "System Manager")

_NEWEST_MRP = """(SELECT pri.custom_mrp_piece FROM `tabPurchase Receipt Item` pri JOIN `tabPurchase Receipt` pr ON pr.name = pri.parent
   WHERE pr.docstatus = 1 AND pr.is_return = 0 AND pri.item_code = i.name AND pri.custom_mrp_piece > 0
   ORDER BY pr.posting_date DESC, pr.posting_time DESC, pri.creation DESC LIMIT 1)"""

REPORT_SQL = {
    # 0: medicines (group Medicine, or any item that has a receipt with an MRP) whose Standard Selling price is missing or 0
    REPORTS[0]: ("Item", """SELECT i.name AS "Item Code:Link/Item:200", i.item_name AS "Product Name::230", IFNULL(i.custom_generic_name, '') AS "Generic Name::200", i.item_group AS "Group::120",
 IFNULL(""" + _NEWEST_MRP + """, 0) AS "Newest receipt MRP:Currency:150", IFNULL(p.price_list_rate, 0) AS "Selling price:Currency:130"
FROM `tabItem` i
LEFT JOIN `tabItem Price` p ON p.item_code = i.name AND p.price_list = 'Standard Selling'
WHERE i.disabled = 0
 AND (i.item_group = 'Medicine' OR EXISTS (SELECT 1 FROM `tabPurchase Receipt Item` x JOIN `tabPurchase Receipt` y ON y.name = x.parent
      WHERE y.docstatus = 1 AND x.item_code = i.name AND x.custom_mrp_piece > 0))
 AND IFNULL(p.price_list_rate, 0) = 0
ORDER BY i.name"""),
    # 1: the price differs from the MRP of the newest receipt (prices follow new receipts only when the receipt is submitted in the browser)
    REPORTS[1]: ("Item", """SELECT x.item_code AS "Item Code:Link/Item:200", it.item_name AS "Product Name::230", IFNULL(it.custom_generic_name, '') AS "Generic Name::200", x.mrp AS "Newest receipt MRP:Currency:150",
 IFNULL(p.price_list_rate, 0) AS "Selling price:Currency:130", x.receipt AS "Newest receipt:Link/Purchase Receipt:170", x.pd AS "Received:Date:110"
FROM (SELECT pri.item_code, pri.custom_mrp_piece AS mrp, pr.name AS receipt, pr.posting_date AS pd,
        ROW_NUMBER() OVER (PARTITION BY pri.item_code ORDER BY pr.posting_date DESC, pr.posting_time DESC, pri.creation DESC) AS rn
      FROM `tabPurchase Receipt Item` pri JOIN `tabPurchase Receipt` pr ON pr.name = pri.parent
      WHERE pr.docstatus = 1 AND pr.is_return = 0 AND pri.custom_mrp_piece > 0) x
JOIN `tabItem` it ON it.name = x.item_code
LEFT JOIN `tabItem Price` p ON p.item_code = x.item_code AND p.price_list = 'Standard Selling'
WHERE x.rn = 1 AND ABS(IFNULL(p.price_list_rate, 0) - x.mrp) > 0.004
ORDER BY x.item_code"""),
    # 2: a batch still in stock whose MRP is higher than the item's selling price
    REPORTS[2]: ("Item", """SELECT pri.item_code AS "Item Code:Link/Item:200", it.item_name AS "Product Name::230", IFNULL(it.custom_generic_name, '') AS "Generic Name::200", pri.batch_no AS "Batch:Link/Batch:200",
 pri.custom_mrp_piece AS "Batch MRP:Currency:110", p.price_list_rate AS "Selling price:Currency:130", b.batch_qty AS "Qty left:Float:90",
 b.expiry_date AS "Expiry:Date:110", pr.name AS "Receipt:Link/Purchase Receipt:170"
FROM `tabPurchase Receipt Item` pri
JOIN `tabPurchase Receipt` pr ON pr.name = pri.parent
JOIN `tabBatch` b ON b.name = pri.batch_no
JOIN `tabItem` it ON it.name = pri.item_code
JOIN `tabItem Price` p ON p.item_code = pri.item_code AND p.price_list = 'Standard Selling' AND p.price_list_rate > 0
WHERE pr.docstatus = 1 AND pr.is_return = 0 AND pri.custom_mrp_piece > p.price_list_rate AND IFNULL(b.batch_qty, 0) > 0
ORDER BY pri.item_code, b.expiry_date"""),
    # 3: safety net for the phone rule, which only the browser enforces: unpaid bills for customers without a phone number
    REPORTS[3]: ("Sales Invoice", """SELECT si.name AS "Sales Invoice:Link/Sales Invoice:170", si.posting_date AS "Date:Date:110", si.customer AS "Customer:Link/Customer:180",
 si.outstanding_amount AS "Owed:Currency:110", si.owner AS "Made by::200", si.is_pos AS "POS:Check:60"
FROM `tabSales Invoice` si JOIN `tabCustomer` c ON c.name = si.customer
WHERE si.docstatus = 1 AND si.is_return = 0 AND si.outstanding_amount > 0.005 AND (c.mobile_no IS NULL OR c.mobile_no = '')
ORDER BY si.posting_date DESC, si.name DESC"""),
}


def setup_reports() -> None:
    """Four Query Reports (SQL only, no Server Script): no selling price, MRP drift, older batch dearer than the price, credit bills for customers
    without a phone number."""
    for name, (ref, sql) in REPORT_SQL.items():
        ensure_doc("Report", name, {"report_name": name, "ref_doctype": ref, "report_type": "Query Report", "is_standard": "No", "query": sql,
                                    "roles": [{"role": r} for r in REPORT_ROLES]})


def main() -> None:
    erp.login()
    setup_vat_inside()
    setup_customer_fields()
    setup_walkin()
    setup_customer_type_default()
    if T.DEMO:  # test users and test customers: never on a real shop
        setup_seller()
        setup_sales_only_user()
        setup_no_phone_customer()
    setup_credit_role_and_controller()
    setup_credit_defaults()
    setup_credit_permissions()
    setup_credit_customers()
    setup_credit_client_script()
    setup_doctor()
    setup_staff_landing()
    setup_sidebar_shortcuts()
    setup_reports()
    setup_return_policy_and_branch()
    setup_price_permissions()
    setup_session_permissions()
    setup_price_client_script()
    import setup_units
    setup_units.apply()
    import print_format
    print_format.setup_bill()
    print_format.setup_purchase_prints()
    import setup_branding
    setup_branding.apply()
    print("prices:", setup_selling_prices())
    print("selling setup done")


if __name__ == "__main__":
    main()
