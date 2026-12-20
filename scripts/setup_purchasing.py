"""Re-runnable setup for the purchasing build. Every record made is logged in purchasing_manifest.json."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp
import tenant as T

DEFAULT_MANIFEST = os.path.join(os.path.dirname(os.path.abspath(__file__)), "purchasing_manifest.json")


def _path():
    return os.environ.get("PURCHASING_MANIFEST", DEFAULT_MANIFEST)


def _load():
    with open(_path()) as f:
        return json.load(f)


def manifest_add(doctype: str, name: str) -> None:
    m = _load()
    if [doctype, name] not in m["created"]:
        m["created"].append([doctype, name])
        with open(_path(), "w") as f:
            json.dump(m, f, indent=1)


def ensure_custom_field(doctype: str, fieldname: str, **props) -> None:
    name = f"{doctype}-{fieldname}"
    body = {"dt": doctype, "fieldname": fieldname, **props}
    if "_error" in erp.doc("Custom Field", name) or not erp.doc("Custom Field", name).get("data"):
        r = erp.create("Custom Field", body)
        assert "_error" not in r, r
    else:
        r = erp.update("Custom Field", name, props)
        assert "_error" not in r, r
    manifest_add("Custom Field", name)


CHECK_PROPS = ("hidden", "read_only", "in_list_view", "reqd", "show_title_field_in_link")


def ensure_property(doctype: str, field: str, prop: str, value) -> None:
    name = f"{doctype}-{field or 'main'}-{prop}"  # Frappe names doctype-level setters "<doctype>-main-<property>"
    existing = erp.doc("Property Setter", name)
    body = {"doc_type": doctype, "doctype_or_field": "DocField" if field else "DocType", "field_name": field or None, "property": prop, "value": str(value),
            "property_type": "Check" if prop in CHECK_PROPS else "Data"}
    if existing.get("data"):
        r = erp.update("Property Setter", name, {"value": str(value)})
    else:
        r = erp.create("Property Setter", body)
    assert "_error" not in r, r
    manifest_add("Property Setter", name)


def ensure_doc(doctype: str, name: str, body: dict) -> None:
    import urllib.parse
    if erp.doc(doctype, name).get("data"):
        r = erp.update(doctype, name, body)
    else:
        r = erp.create(doctype, {**body, "name": name})
    assert "_error" not in r, r
    manifest_add(doctype, name)


def setup_item_groups() -> None:
    for g in ("Medicine", "Other (non-medicine)"):
        ensure_doc("Item Group", g, {"item_group_name": g, "parent_item_group": "All Item Groups", "is_group": 0})


def setup_fields() -> None:
    ensure_custom_field("Supplier", "custom_dda_no", fieldtype="Data", label="DDA no.", insert_after="tax_id")
    for dt in ("Purchase Order", "Purchase Receipt", "Purchase Invoice"):
        ensure_custom_field(dt, "custom_supplier_dda_no", fieldtype="Data", label="Supplier DDA no.", read_only=1,
                            fetch_from="supplier.custom_dda_no", insert_after="supplier_name")
    # Item form (Piece A2): Product Name (item_name) required for every item; Generic Name shown and required only for Medicine (the server clears it for other groups,
    # zunkiree_pharma/items.py); Manufacturer required for Medicine. mandatory_depends_on is a form rule: API and imports can skip it.
    med = "eval:doc.item_group=='Medicine'"
    want = {"label": "Generic Name", "hidden": 0, "depends_on": med, "mandatory_depends_on": med}
    cur = erp.doc("Custom Field", "Item-custom_generic_name").get("data") or {}
    for k, v in want.items():
        if cur and (cur.get(k) or 0 if k == "hidden" else cur.get(k) or "") != v:
            manifest_restore("Custom Field", "Item-custom_generic_name", k, cur.get(k) if cur.get(k) is not None else ("" if k != "hidden" else 0))
    ensure_custom_field("Item", "custom_generic_name", fieldtype="Data", insert_after="item_name", reqd=0, **want)
    ensure_property("Item", "item_name", "label", "Product Name")
    ensure_property("Item", "item_name", "reqd", 1)
    ensure_property("Item", "item_name", "mandatory_depends_on", "")
    ensure_property("Item", "default_item_manufacturer", "mandatory_depends_on", med)
    ensure_custom_field("Item", "custom_pieces_per_strip", fieldtype="Float", label="Pieces per strip (for MRP per piece)", default="1", insert_after="item_group")
    ensure_custom_field("Item", "custom_shelf_no", fieldtype="Data", label="Shelf no.", insert_after="item_group")
    ensure_custom_field("Item", "custom_expiry_return", fieldtype="Check", label="Expiry return allowed", insert_after="custom_shelf_no")
    ensure_custom_field("Item", "custom_return_months", fieldtype="Int", label="Return alert months before expiry", default="3",
                        insert_after="custom_expiry_return", depends_on="custom_expiry_return")
    # the column beside Product Name is the Generic Name (blank when the item has none); the row's own item_name is hidden (see setup_grids)
    ensure_custom_field("Purchase Order Item", "custom_generic_name", fieldtype="Data", label="Generic Name", read_only=1, in_list_view=1, hidden=0,
                        fetch_from="item_code.custom_generic_name", insert_after="item_name")
    ensure_custom_field("Sales Invoice Item", "custom_generic_name", fieldtype="Data", label="Generic Name", read_only=1, in_list_view=1, hidden=0,
                        fetch_from="item_code.custom_generic_name", insert_after="item_name")
    for dt in ("Purchase Receipt Item", "Purchase Invoice Item"):
        g = dict(fieldtype="Data", read_only=1, fetch_from="item_code.custom_generic_name", label="Generic Name", in_list_view=1, hidden=0, insert_after="item_name")
        ensure_custom_field(dt, "custom_generic_name", **g)
        ensure_custom_field(dt, "custom_pharmacy_sb", fieldtype="Section Break", label="Batch, bonus and expiry return", insert_after="custom_generic_name")
        ensure_custom_field(dt, "custom_batch_code", fieldtype="Data", label="Batch no.", in_list_view=1, insert_after="custom_pharmacy_sb")
        ensure_custom_field(dt, "custom_expiry_date", fieldtype="Date", label="Expiry date", in_list_view=1, insert_after="custom_batch_code")
        ensure_custom_field(dt, "custom_shelf_no", fieldtype="Data", label="Shelf no.", fetch_from="item_code.custom_shelf_no", fetch_if_empty=1, insert_after="custom_expiry_date")
        ensure_custom_field(dt, "custom_pharmacy_cb1", fieldtype="Column Break", insert_after="custom_shelf_no")
        ensure_custom_field(dt, "custom_paid_qty", fieldtype="Float", label="Purchase qty", in_list_view=1, insert_after="custom_pharmacy_cb1")
        ensure_custom_field(dt, "custom_bonus_qty", fieldtype="Float", label="Bonus qty", default="0", in_list_view=1 if dt == "Purchase Invoice Item" else 0, insert_after="custom_paid_qty")
        ensure_custom_field(dt, "custom_bill_rate", fieldtype="Currency", label="Rate (as on supplier bill)", in_list_view=1, insert_after="custom_bonus_qty")
        ensure_custom_field(dt, "custom_pharmacy_cb2", fieldtype="Column Break", insert_after="custom_bill_rate")
        ensure_custom_field(dt, "custom_expiry_return", fieldtype="Check", label="Expiry return", fetch_from="item_code.custom_expiry_return", fetch_if_empty=1, insert_after="custom_pharmacy_cb2")
        ensure_custom_field(dt, "custom_return_months", fieldtype="Int", label="Months before expiry (alert)", fetch_from="item_code.custom_return_months", fetch_if_empty=1, insert_after="custom_expiry_return")
        ensure_custom_field(dt, "custom_mrp_strip", fieldtype="Currency", label="MRP per strip", insert_after="custom_return_months")
        ensure_custom_field(dt, "custom_mrp_piece", fieldtype="Currency", label="MRP per piece", read_only=1, insert_after="custom_mrp_strip")


def setup_bs_fields() -> None:
    """A B.S. date text field beside each English date listed in scripts/bs_fields.json (generated from bs_dates.py by build_bs_dates.py). The server hook and the
    browser script fill it and read it; outside 2080-2084 it stays blank."""
    for dt, rows in json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "bs_fields.json"))).items():
        has_set_posting_time = bool(erp.get("DocField", filters=[["parent", "=", dt], ["fieldname", "=", "set_posting_time"]], fields=["name"]).get("data"))
        for ad, bs, label in rows:
            # the B.S. field is read-only exactly when the English one is: ERPNext works the due date out from the payment terms, and sets the posting date to today unless "Edit Posting Date" is ticked
            ro = "eval:doc.payment_terms_template" if ad == "due_date" else ("eval:!doc.set_posting_time" if ad == "posting_date" and has_set_posting_time else "")
            ensure_custom_field(dt, bs, fieldtype="Data", label=label, insert_after=ad, read_only=0, read_only_depends_on=ro,
                                description="Fills from the English date. Type a B.S. date as YYYY/MM/DD and the English date follows. Shown for 2080 to 2084 only.")


def setup_grids() -> None:
    # Receipt table: 7 columns. item_code column shows the generic name (Item title field).
    for f in ("qty", "rejected_qty", "rate"):
        ensure_property("Purchase Receipt Item", f, "in_list_view", 0)
    for f in ("qty", "rate"):
        ensure_property("Purchase Receipt Item", f, "read_only", 1)
    ensure_property("Purchase Receipt Item", "use_serial_batch_fields", "default", 1)
    # 4 decimals on rates so 110 x 7.2727 = 800.00 (at 2 decimals it would be 799.70)
    for dt in ("Purchase Receipt Item", "Purchase Invoice Item"):
        for f in ("rate", "net_rate", "base_rate", "base_net_rate", "price_list_rate", "rate_with_margin", "valuation_rate"):
            if erp.get("DocField", filters=[["parent", "=", dt], ["fieldname", "=", f]], fields=["name"]).get("data"):
                ensure_property(dt, f, "precision", 4)
    # Order table: Medicine, Generic name, Manufacturer, Required By, Qty, Rate, Amount (UOM and warehouse move to the pop-up)
    ensure_property("Purchase Order Item", "manufacturer", "in_list_view", 1)
    ensure_property("Purchase Order Item", "uom", "in_list_view", 1)  # Task 18: the unit and its factor are visible on every purchase table
    for dt in ("Purchase Order Item", "Purchase Receipt Item", "Purchase Invoice Item"):
        ensure_property(dt, "uom", "in_list_view", 1)
        if dt != "Purchase Receipt Item":  # receipt table: 8 columns (Task 22)
            ensure_property(dt, "conversion_factor", "in_list_view", 1)
    ensure_property("Purchase Order Item", "warehouse", "in_list_view", 0)
    ensure_property("Purchase Order Item", "schedule_date", "in_list_view", 0)  # no Required By column on the order (user, 2026-12-04); still filled from the order's own date
    ensure_property("Purchase Order Item", "from_warehouse", "in_list_view", 0)
    # Invoice table: show bill rate and bonus beside amount.
    ensure_property("Purchase Invoice Item", "rate", "in_list_view", 0)
    ensure_property("Purchase Invoice Item", "qty", "in_list_view", 0)
    ensure_property("Purchase Invoice Item", "qty", "read_only", 1)
    ensure_property("Purchase Invoice Item", "rate", "read_only", 1)
    # Update Stock hidden and off: stock goes up on the receipt only
    ensure_property("Purchase Invoice", "update_stock", "default", 0)
    ensure_property("Purchase Invoice", "update_stock", "hidden", 1)
    ensure_property("Item", "", "title_field", "item_name")
    ensure_property("Item", "", "show_title_field_in_link", 1)  # the picker lists the Product Name; the grid cell is made name-only by brand.js
    # item picker column: ERPNext's own item search shows the brand name; the dropdown also lists the generic name and searches it
    # Item Code is automatic and never shown: the item_code column is the picker, headed "Product Name" (brand.js makes its cell name-only); no Item Name column
    for dt in ("Purchase Order Item", "Purchase Receipt Item", "Purchase Invoice Item", "Sales Invoice Item"):
        ensure_property(dt, "item_code", "label", "Product Name")
        ensure_property(dt, "item_name", "in_list_view", 0)
        ensure_property(dt, "item_name", "reqd", 0)  # ERPNext refuses a hidden field that is also mandatory; the row's name is filled from the item (fetch_from) either way
        ensure_property(dt, "item_name", "hidden", 1)  # no "Item Name" anywhere in the table, the column chooser or the row pop-up: Product Name and Generic Name are shown instead





def _report_sql() -> str:
    parts = []
    for parent, child in (("Purchase Receipt", "Purchase Receipt Item"), ("Purchase Invoice", "Purchase Invoice Item")):
        parts.append(f"""SELECT p.name AS `Document:Data:170`, '{parent}' AS `Type:Data:130`, i.idx AS `Row:Int:50`,
 i.item_code AS `Item:Data:130`, i.custom_paid_qty AS `Paid qty:Float:80`, i.custom_bonus_qty AS `Bonus:Float:70`,
 i.qty AS `Qty:Float:70`, i.amount AS `Amount:Currency:100`,
 CASE WHEN ABS(i.qty-(i.custom_paid_qty+IFNULL(i.custom_bonus_qty,0)))>0.0001 THEN 'Qty is not paid + bonus'
      WHEN ABS(i.amount-i.custom_paid_qty*IFNULL(i.custom_bill_rate,0))>0.01 THEN 'Amount is not paid qty x bill rate'
      ELSE 'Batch code typed but no batch' END AS `Problem:Data:230`
FROM `tab{parent}` p JOIN `tab{child}` i ON i.parent=p.name
WHERE p.docstatus<2 AND (
 (i.custom_paid_qty IS NOT NULL AND (ABS(i.qty-(i.custom_paid_qty+IFNULL(i.custom_bonus_qty,0)))>0.0001
   OR ABS(i.amount-i.custom_paid_qty*IFNULL(i.custom_bill_rate,0))>0.01))
 OR (IFNULL(i.custom_batch_code,'')<>'' AND IFNULL(i.batch_no,'')=''))""")
    return "\nUNION ALL\n".join(parts)


def setup_mismatch_report() -> None:
    ensure_doc("Report", T.PREFIX + "Bonus Mismatch", {"report_name": T.PREFIX + "Bonus Mismatch", "ref_doctype": "Purchase Receipt",
        "report_type": "Query Report", "is_standard": "No", "query": _report_sql(),
        "roles": [{"role": r} for r in ("Accounts Manager", "Accounts User", "Purchase Manager", "Stock Manager", "System Manager")]})


BONUS_JS = r"""
UNIT_RULES_PLACEHOLDER
function recalc_row(frm, cdt, cdn) {
  const r = locals[cdt][cdn];
  const paid = flt(r.custom_paid_qty), bonus = flt(r.custom_bonus_qty), bill = flt(r.custom_bill_rate);
  const qty = paid + bonus;
  if (!qty) { return; }
  if (frm.doctype === 'Purchase Receipt') {
    frappe.model.set_value(cdt, cdn, 'received_qty', qty + flt(r.rejected_qty));
  }
  const spread = flt(paid * bill / qty, 4);
  // price list rate, margin and both discounts are reset too, or ERPNext would put the PO's price (e.g. 8) back
  frappe.model.set_value(cdt, cdn, 'discount_percentage', 0);
  frappe.model.set_value(cdt, cdn, 'discount_amount', 0);  // a PO price below the price list comes over as a discount amount (8 - 6 = 2): left alone, ERPNext takes 2 off the bill rate again
  frappe.model.set_value(cdt, cdn, 'margin_type', '');
  frappe.model.set_value(cdt, cdn, 'margin_rate_or_amount', 0);
  frappe.model.set_value(cdt, cdn, 'price_list_rate', spread);
  frappe.model.set_value(cdt, cdn, 'rate_with_margin', spread);
  frappe.model.set_value(cdt, cdn, 'qty', qty);
  frappe.model.set_value(cdt, cdn, 'rate', spread);
}
function recalc_mrp(cdt, cdn) {
  // MRP per piece = the MRP typed for the unit bought / that row's conversion factor (pieces in the unit): Task 18, replaces the old "pieces per strip" item field
  const r = locals[cdt][cdn];
  if (!r.item_code) { return; }
  frappe.model.set_value(cdt, cdn, 'custom_mrp_piece', zkMrpPiece(r.custom_mrp_strip, r.conversion_factor));
}
const ROW_EVENTS = {
  custom_paid_qty: (frm, cdt, cdn) => recalc_row(frm, cdt, cdn),
  custom_bonus_qty: (frm, cdt, cdn) => recalc_row(frm, cdt, cdn),
  custom_bill_rate: (frm, cdt, cdn) => recalc_row(frm, cdt, cdn),
  custom_mrp_strip: (frm, cdt, cdn) => recalc_mrp(cdt, cdn),
  conversion_factor: (frm, cdt, cdn) => recalc_mrp(cdt, cdn),
  uom: (frm, cdt, cdn) => setTimeout(() => recalc_mrp(cdt, cdn), 1200),
};
BATCH_EVENTS_PLACEHOLDER
frappe.ui.form.on('ROW_DOCTYPE', ROW_EVENTS);
"""

BATCH_JS = r"""
async function make_batch(frm, cdt, cdn) {
  const r = locals[cdt][cdn];
  if (!r.item_code || !r.custom_batch_code || !r.custom_expiry_date) { return; }
  const batch_id = r.item_code + '-' + r.custom_batch_code.trim();
  const found = await frappe.db.get_value('Batch', batch_id, ['name', 'expiry_date']);
  if (found.message && found.message.name) {
    if (found.message.expiry_date && found.message.expiry_date !== r.custom_expiry_date) {
      frappe.msgprint(__('Batch {0} already exists with expiry {1}. Using that expiry.', [batch_id, found.message.expiry_date]));
      frappe.model.set_value(cdt, cdn, 'custom_expiry_date', found.message.expiry_date);
    }
  } else {
    await frappe.call({method: 'frappe.client.insert', args: {doc: {doctype: 'Batch', batch_id: batch_id, item: r.item_code, expiry_date: r.custom_expiry_date}}});
  }
  frappe.model.set_value(cdt, cdn, 'use_serial_batch_fields', 1);
  frappe.model.set_value(cdt, cdn, 'batch_no', batch_id);
}
ROW_EVENTS.custom_batch_code = (frm, cdt, cdn) => make_batch(frm, cdt, cdn);
ROW_EVENTS.custom_expiry_date = (frm, cdt, cdn) => make_batch(frm, cdt, cdn);
ROW_EVENTS.item_code = (frm, cdt, cdn) => make_batch(frm, cdt, cdn);
// Rows made from a Purchase Order: fill Purchase qty and Rate from the PO once per row, only while the receipt is still unsaved.
// A saved, reopened or refreshed receipt never gets the PO numbers back (is_new() is false; the row list is remembered per form).
function po_prefill(frm) {
  if (!frm.is_new()) { return; }
  frm.__zk_po_done = frm.__zk_po_done || {};
  (frm.doc.items || []).forEach(r => {
    if (frm.__zk_po_done[r.name]) { return; }
    frm.__zk_po_done[r.name] = 1;
    const v = zkPoPrefill(r);
    if (!v) { return; }
    if (v.custom_bill_rate !== undefined) { frappe.model.set_value(r.doctype, r.name, 'custom_bill_rate', v.custom_bill_rate); }
    if (v.custom_paid_qty !== undefined) { frappe.model.set_value(r.doctype, r.name, 'custom_paid_qty', v.custom_paid_qty); }
  });
}
frappe.ui.form.on('Purchase Receipt', {
  refresh: po_prefill,
  validate(frm) {
    (frm.doc.items || []).forEach(r => {
      if (r.item_code && flt(r.custom_paid_qty) <= 0) {
        frappe.throw(__('Row {0}: enter the Purchase qty (the number you paid for).', [r.idx]));
      }
    });
  }
});
"""


MFR_JS = """
// ERPNext limits this list to makers already linked to the medicine; the owner wants all manufacturers.
// ERPNext sets its own list late on first load, so this is re-applied at every later step.
function all_makers(frm) {
  frm.set_query('manufacturer', 'items', function () { return {filters: {}}; });
}
frappe.ui.form.on('DOCTYPE_NAME', {
  setup: all_makers, onload: all_makers, refresh: all_makers, onload_post_render: all_makers,
  items_add: all_makers, items_on_form_rendered: all_makers
});
frappe.ui.form.on('DOCTYPE_NAME Item', {
  form_render: (frm) => all_makers(frm),
  item_code: (frm) => setTimeout(() => all_makers(frm), 1500),
  manufacturer_focus: (frm) => all_makers(frm)
});
"""


def setup_manufacturer_scripts() -> None:
    for parent in ("Purchase Order", "Purchase Receipt", "Purchase Invoice"):
        ensure_doc("Client Script", f"{T.PREFIX}{parent} manufacturer", {"dt": parent, "view": "Form", "enabled": 1,
                                                                  "script": MFR_JS.replace("DOCTYPE_NAME", parent)})


def setup_client_scripts() -> None:
    for parent, row, with_batch in (("Purchase Receipt", "Purchase Receipt Item", True), ("Purchase Invoice", "Purchase Invoice Item", False)):
        js = BONUS_JS.replace("UNIT_RULES_PLACEHOLDER", open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "unit_rules.js")).read()).replace("BATCH_EVENTS_PLACEHOLDER", BATCH_JS if with_batch else "").replace("ROW_DOCTYPE", row)
        ensure_doc("Client Script", f"{T.PREFIX}{parent} bonus", {"dt": parent, "view": "Form", "enabled": 1, "script": js})


def manifest_restore(doctype: str, name: str, field: str, old_value) -> None:
    m = _load()
    m.setdefault("restore", [])
    entry = [doctype, name, field, old_value]
    if entry not in m["restore"]:
        m["restore"].append(entry)
        with open(_path(), "w") as f:
            json.dump(m, f, indent=1)


def setup_stock_settings() -> None:
    cur = erp.doc("Stock Settings", "Stock Settings")["data"].get("over_delivery_receipt_allowance") or 0
    if cur != 25:
        manifest_restore("Stock Settings", "Stock Settings", "over_delivery_receipt_allowance", cur)
        r = erp.update("Stock Settings", "Stock Settings", {"over_delivery_receipt_allowance": 25})
        assert "_error" not in r, r


def setup_item_manufacturer() -> None:
    """Make ERPNext's own 'default manufacturer' on the medicine editable and visible; every PO/receipt/invoice line then fills from it."""
    f = "default_item_manufacturer"
    ensure_property("Item", f, "label", "Manufacturer")
    ensure_property("Item", f, "read_only", 0)
    # move it up next to the names (a Property Setter "field_order" is what Customize Form saves when fields are dragged)
    m = erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": "Item"})
    order = [x["fieldname"] for x in next(d for d in m["docs"] if d["name"] == "Item")["fields"]]
    if order.index(f) > order.index("item_group"):
        order.remove(f)
        order.insert(order.index("custom_generic_name") + 1, f)
        ensure_property("Item", "", "field_order", json.dumps(order))


def setup_item_naming() -> None:
    # Item Code is automatic (STO-ITEM-year-number) and never shown; staff type the Product Name (item_name). A code sent by API is overwritten.
    cur = erp.doc("Stock Settings", "Stock Settings")["data"].get("item_naming_by")
    if cur != "Naming Series":
        manifest_restore("Stock Settings", "Stock Settings", "item_naming_by", cur)
        r = erp.update("Stock Settings", "Stock Settings", {"item_naming_by": "Naming Series"})
        assert "_error" not in r, r


def setup_buying_settings() -> None:
    # "Maintain same rate" forces a receipt rate back to the PO rate, which breaks the bonus spread (7.2727 vs 8).
    cur = erp.doc("Buying Settings", "Buying Settings")["data"].get("maintain_same_rate")
    if cur != 0:
        manifest_restore("Buying Settings", "Buying Settings", "maintain_same_rate", cur)
        r = erp.update("Buying Settings", "Buying Settings", {"maintain_same_rate": 0})
        assert "_error" not in r, r
    # An invoice can only be made after a receipt exists (stock is added on the receipt). Was set by hand on the test site; a fresh site has "No".
    cur = erp.doc("Buying Settings", "Buying Settings")["data"].get("pr_required")
    if cur != "Yes":
        manifest_restore("Buying Settings", "Buying Settings", "pr_required", cur)
        r = erp.update("Buying Settings", "Buying Settings", {"pr_required": "Yes"})
        assert "_error" not in r, r


def setup_roles_users() -> None:
    ensure_doc("Role", "Accounts Approver", {"role_name": "Accounts Approver", "desk_access": 1})
    if not erp.doc("Role", "Purchase Approver").get("data"):  # made by hand on the test site; a new empty site has none
        ensure_doc("Role", "Purchase Approver", {"role_name": "Purchase Approver", "desk_access": 1})
    users = {
        "test-approver@example.com": ("Approver", ["Purchase Approver", "Purchase Manager", "Purchase User", "Stock User"]),
        "test-accounts@example.com": ("Accounts", ["Accounts User", "Accounts Approver", "Stock User", "Purchase User"]),
    }
    for email, (first, roles) in (users.items() if T.DEMO else ()):  # test users only on the test site
        body = {"email": email, "first_name": "TEST " + first, "send_welcome_email": 0, "new_password": erp.test_password(),
                "roles": [{"role": r} for r in roles]}
        if erp.doc("User", email).get("data"):
            r = erp.update("User", email, {"roles": body["roles"]})
        else:
            r = erp.create("User", body)
        assert "_error" not in r, r
        manifest_add("User", email)


def _workflow(doctype: str, name: str, sender_role: str, approver_role: str) -> None:
    states = [("Draft", 0, sender_role), ("Pending Approval", 0, approver_role), ("Approved", 1, approver_role), ("Rejected", 0, sender_role)]
    trans = [("Draft", "Send for Approval", "Pending Approval", sender_role),
             ("Pending Approval", "Approve", "Approved", approver_role),
             ("Pending Approval", "Reject", "Rejected", approver_role),
             ("Rejected", "Send for Approval", "Pending Approval", sender_role)]
    for st in ("Draft", "Pending Approval", "Approved", "Rejected"):  # a new empty site has none of these (the test site had them made by hand)
        if not erp.doc("Workflow State", st).get("data"):
            ensure_doc("Workflow State", st, {"workflow_state_name": st})
    for ac in ("Send for Approval", "Approve", "Reject"):
        if not erp.doc("Workflow Action Master", ac).get("data"):
            ensure_doc("Workflow Action Master", ac, {"workflow_action_name": ac})
    body = {"workflow_name": name, "document_type": doctype, "is_active": 1, "workflow_state_field": "workflow_state",
            "states": [{"state": st, "doc_status": str(ds), "allow_edit": role,
                        # Invoice: once Approved, lists and the form header show Paid / Unpaid / Overdue instead of "Approved"
                        "avoid_status_override": 1 if (doctype == "Purchase Invoice" and st == "Approved") else 0} for st, ds, role in states],
            "transitions": [{"state": a, "action": act, "next_state": b, "allowed": role, "allow_self_approval": 1} for a, act, b, role in trans]}
    ensure_doc("Workflow", name, body)
    manifest_add("Custom Field", f"{doctype}-workflow_state")


def setup_workflows() -> None:
    old = T.PREFIX + "Purchase Receipt Approval"
    if erp.doc("Workflow", old).get("data", {}).get("is_active"):
        manifest_restore("Workflow", old, "is_active", 1)
        erp.update("Workflow", old, {"is_active": 0})
    _workflow("Purchase Order", T.PREFIX + "Purchase Order Approval", "Purchase User", "Purchase Approver")
    _workflow("Purchase Invoice", T.PREFIX + "Purchase Invoice Approval", "Accounts User", "Accounts Approver")


PM = "/api/method/frappe.core.page.permission_manager.permission_manager."


def _perm(method: str, **args):
    r = erp.call("POST", PM + method, args)
    assert "_error" not in r, r
    return r


def setup_permissions() -> None:
    """Only the approver role may submit a PO or an invoice, so nobody can skip approval by API or by a stray button."""
    plan = {"Purchase Order": ("Purchase Approver", ["Purchase Manager", "Purchase User"]),
            "Purchase Invoice": ("Accounts Approver", ["Accounts Manager", "Accounts User"])}
    for dt, (approver, others) in plan.items():
        have = {(x["role"], x.get("permlevel")) for x in erp.call("GET", PM + "get_permissions", params={"doctype": dt}).get("message", [])}
        if (approver, 0) not in have:
            _perm("add", parent=dt, role=approver, permlevel=0)
        for ptype in ("read", "write", "submit", "cancel", "amend", "report", "print", "email"):
            _perm("update", doctype=dt, role=approver, permlevel=0, ptype=ptype, value=1)
        for role in others:
            _perm("update", doctype=dt, role=role, permlevel=0, ptype="submit", value=0)
        m = _load()
        m.setdefault("reset_perms", [])
        if dt not in m["reset_perms"]:
            m["reset_perms"].append(dt)
            with open(_path(), "w") as f:
                json.dump(m, f, indent=1)


def setup_notifications() -> None:
    ensure_doc("Notification", T.PREFIX + "Goods received, bill pending", {
        "document_type": "Purchase Receipt", "event": "Submit", "enabled": 1, "channel": "System Notification", "send_system_notification": 1,
        "subject": "Goods received, bill pending: {{ doc.name }}",
        "message": "<p>Goods from {{ doc.supplier_name or doc.supplier }} were received on {{ doc.name }}. Make the Purchase Invoice from this receipt when the bill is ready.</p>",
        "recipients": [{"receiver_by_role": "Accounts Approver"}]})
    ensure_doc("Notification", T.PREFIX + "Expiry return due (90 days)", {
        "document_type": "Batch", "event": "Days Before", "date_changed": "expiry_date", "days_in_advance": 90, "enabled": 1,
        "channel": "System Notification", "send_system_notification": 1, "condition": "doc.batch_qty > 0",
        "subject": "Batch {{ doc.name }} expires in 90 days",
        "message": "<p>Batch {{ doc.name }} ({{ doc.item_name or doc.item }}) expires on {{ doc.expiry_date }}. Check the Expiry Return Due report to see which lines can be returned to the supplier.</p>",
        "recipients": [{"receiver_by_role": "Purchase Approver"}]})


def setup_expiry_return_report() -> None:
    sql = """SELECT p.name AS `Receipt:Data:150`, p.supplier AS `Supplier:Data:150`, i.item_code AS `Item:Data:130`,
 i.item_name AS `Generic name:Data:190`, i.batch_no AS `Batch:Data:170`, b.expiry_date AS `Expiry:Date:100`,
 IFNULL(i.custom_return_months,3) AS `Alert months:Int:90`,
 DATE_SUB(b.expiry_date, INTERVAL IFNULL(i.custom_return_months,3) MONTH) AS `Return alert from:Date:120`, b.batch_qty AS `Qty left:Float:80`
FROM `tabPurchase Receipt` p
JOIN `tabPurchase Receipt Item` i ON i.parent = p.name
JOIN `tabBatch` b ON b.name = i.batch_no
WHERE p.docstatus = 1 AND i.custom_expiry_return = 1 AND b.batch_qty > 0 AND b.expiry_date >= CURDATE()
 AND CURDATE() >= DATE_SUB(b.expiry_date, INTERVAL IFNULL(i.custom_return_months,3) MONTH)
ORDER BY b.expiry_date"""
    ensure_doc("Report", T.PREFIX + "Expiry Return Due", {"report_name": T.PREFIX + "Expiry Return Due", "ref_doctype": "Purchase Receipt",
        "report_type": "Query Report", "is_standard": "No", "query": sql,
        "roles": [{"role": r} for r in ("Purchase Manager", "Purchase User", "Purchase Approver", "Stock Manager", "Accounts Manager", "System Manager")]})


def setup_payment_modes() -> None:
    ensure_doc("Account", f"{T.PREFIX}Wallet - {T.ABBR}", {"account_name": T.PREFIX + "Wallet", "company": T.COMPANY, "parent_account": f"Bank Accounts - {T.ABBR}",
                                               "account_type": "Bank", "is_group": 0})
    modes = {"Cheque": ("Bank", f"{T.PREFIX}Bank - {T.ABBR}"), "Bank Transfer": ("Bank", f"{T.PREFIX}Bank - {T.ABBR}"),
             "Mobile Banking": ("Bank", f"{T.PREFIX}Bank - {T.ABBR}"), "E-wallet": ("General", f"{T.PREFIX}Wallet - {T.ABBR}")}
    for mode, (typ, acct) in modes.items():
        accounts = [{"company": T.COMPANY, "default_account": acct}]
        if erp.doc("Mode of Payment", mode).get("data"):
            r = erp.update("Mode of Payment", mode, {"accounts": accounts})
            assert "_error" not in r, r
            manifest_restore("Mode of Payment", mode, "accounts", [])
        else:
            r = erp.create("Mode of Payment", {"mode_of_payment": mode, "type": typ, "enabled": 1, "accounts": accounts})
            assert "_error" not in r, r
            manifest_add("Mode of Payment", mode)


if __name__ == "__main__":
    erp.login()
    setup_item_groups()
    setup_grids()  # first: the row properties before the fields are re-saved
    setup_fields()
    setup_bs_fields()
    setup_grids()
    setup_mismatch_report()
    setup_client_scripts()
    setup_manufacturer_scripts()
    setup_stock_settings()
    setup_buying_settings()
    setup_item_manufacturer()
    setup_item_naming()
    setup_item_naming()
    setup_roles_users()
    setup_workflows()
    setup_permissions()
    setup_notifications()
    setup_expiry_return_report()
    setup_payment_modes()
    print("setup done")
