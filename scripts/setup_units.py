"""Task 18: several units per medicine (Pcs, Strip, Box and any other) using ERPNext's own unit table on the Item (UOMs tab).
Re-runnable. Everything made or changed is in selling_manifest.json (undo_selling.py puts the old values back). No restart.
- Unit 'Pcs' (whole numbers) is the default stock unit for NEW items; old items keep 'Nos'. Pcs, Strip and Box take whole numbers only.
- Stock Settings: 'only the units defined on the item' ON, so the unit dropdown (POS too) lists just the item's own units.
- Client Scripts refuse a purchase row whose unit is not in the item's table (browser only); a report lists such rows made any other way.
- MRP per piece = MRP typed for the unit bought / the row's factor (script in setup_purchasing.BONUS_JS + unit_rules.js).
- New medicines are sold in Strip by default (Client Script on Item; the POS then opens a line in Strip).
- The old 'Pieces per strip' item field is kept, hidden, marked not used."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp
import tenant as T
import setup_purchasing as sp   # sp: the purchasing build's own records (grid columns, bonus scripts); ss: THIS build's records and manifest
import setup_selling as ss

UNIT_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "unit_rules.js")
CHECKS_JS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "purchase_checks.js")
REPORT = T.PREFIX + "Unit not in item table"
ITEM_CS = T.PREFIX + "Item default units"
MED, BAND, SYRUP = "TEST-UNIT-MED", "TEST-UNIT-BANDAGE", "TEST-UNIT-SYRUP"
WHOLE_UNITS = ("Pcs", "Bottle", "Carton", "Tube", "Vial")  # units made here, whole numbers only (liquids are sold as whole bottles; no ml selling)

CHECK_JS = """
frappe.ui.form.on('DOCTYPE_NAME', {
  async validate(frm) {
    for (const r of (frm.doc.items || [])) {
      if (!r.item_code || !r.uom) { continue; }
      const it = await frappe.db.get_value('Item', r.item_code, 'stock_uom');
      const stock = it.message && it.message.stock_uom;
      if (!stock || r.uom === stock) { continue; }
      const res = await frappe.call({method: 'frappe.client.get_list', args: {doctype: 'UOM Conversion Detail', parent: 'Item',
        filters: {parent: r.item_code, uom: r.uom}, fields: ['uom'], limit_page_length: 100}});
      const msg = zkUnitProblem(r.item_code, r.uom, stock, (res.message || []).map(x => x.uom));
      if (msg) { frappe.throw(__('Row {0}: {1}', [r.idx, msg])); }
    }
  }
});
"""

ITEM_JS = """
// New medicines are sold in Strip when the item has a Strip row in its unit table (the POS then opens a line in Strip).
function zkDefaultUnits(frm) {
  if (frm.doc.item_group !== 'Medicine' || frm.doc.sales_uom) { return; }
  if ((frm.doc.uoms || []).some(r => r.uom === 'Strip')) { frm.set_value('sales_uom', 'Strip'); }
}
// The two boxes fill the UOMs table on save (Strip = Pcs per Strip, Box = Pcs per Strip x Strips per Box); other rows stay.
function zkApplyUnitBoxes(frm) {
  const res = zkUnitRows((frm.doc.uoms || []).map(r => ({uom: r.uom, conversion_factor: r.conversion_factor})), frm.doc.custom_pcs_per_strip, frm.doc.custom_strips_per_box);
  if (res.error) { frappe.throw(__(res.error)); }
  res.rows.filter(r => r.uom === 'Strip' || r.uom === 'Box').forEach(w => {
    const have = (frm.doc.uoms || []).find(r => r.uom === w.uom);
    if (have) { frappe.model.set_value(have.doctype, have.name, 'conversion_factor', w.conversion_factor); }
    else { const n = frm.add_child('uoms'); n.uom = w.uom; n.conversion_factor = w.conversion_factor; }
  });
  frm.refresh_field('uoms');
}
frappe.ui.form.on('Item', { item_group: zkDefaultUnits, validate(frm) { zkApplyUnitBoxes(frm); zkDefaultUnits(frm); } });
"""


def _rows_sql() -> str:
    parts = []
    for parent, child in (("Purchase Order", "Purchase Order Item"), ("Purchase Receipt", "Purchase Receipt Item"),
                          ("Purchase Invoice", "Purchase Invoice Item"), ("Sales Invoice", "Sales Invoice Item")):
        parts.append(f"""SELECT '{parent}' AS dt, p.name AS doc, i.item_code, i.uom, i.conversion_factor AS cf, i.stock_uom, p.docstatus
 FROM `tab{child}` i JOIN `tab{parent}` p ON p.name = i.parent
 WHERE p.docstatus < 2 AND i.uom <> i.stock_uom
   AND NOT EXISTS (SELECT 1 FROM `tabUOM Conversion Detail` d WHERE d.parenttype = 'Item' AND d.parent = i.item_code AND d.uom = i.uom)""")
    return "SELECT dt AS `Document type:Data:130`, doc AS `Document:Data:170`, item_code AS `Item:Data:170`, uom AS `Unit:Data:70`, cf AS `Factor used:Float:90`,\n stock_uom AS `Stock unit:Data:80`, IF(docstatus=1,'Submitted','Draft') AS `Status:Data:90`\nFROM (" + "\nUNION ALL\n".join(parts) + ") x ORDER BY dt, doc"


def _restore_field(doctype: str, name: str, field: str, new) -> None:
    cur = erp.doc(doctype, name)["data"].get(field)
    if cur != new:
        ss.manifest_restore(doctype, name, field, cur)
        r = erp.update(doctype, name, {field: new})
        assert "_error" not in r, r


def setup_units_and_settings() -> None:
    for u in WHOLE_UNITS:
        ss.ensure_doc("UOM", u, {"uom_name": u, "enabled": 1, "must_be_whole_number": 1})
    for u in ("Strip", "Box"):
        if not erp.doc("UOM", u).get("data"):  # a new empty site has no Strip/Box yet (the test site had them made by hand)
            ss.ensure_doc("UOM", u, {"uom_name": u, "enabled": 1, "must_be_whole_number": 1})
        _restore_field("UOM", u, "must_be_whole_number", 1)
    _restore_field("Stock Settings", "Stock Settings", "stock_uom", "Pcs")
    _restore_field("Stock Settings", "Stock Settings", "allow_uom_with_conversion_rate_defined_in_item", 1)


def setup_test_items() -> None:
    # shortcut: items are made with a fixed item_code and found by it; with Item Naming By = Naming Series the code becomes STO-ITEM-..., so on a fresh site with
    # TENANT_DEMO=1 they would be made again on every run. apply() calls this only when T.DEMO (Nexa and other real shops run with TENANT_DEMO=0); upgrade to
    # lookup by unique item_name before building a new demo/test site.
    """Two test items (made once): a medicine sold in Strip and a bandage that has no Strip. The old Nos items and item 1234 are not touched."""
    if not erp.doc("Item", MED).get("data"):
        r = erp.create("Item", {"item_code": MED, "item_name": "TEST-UNIT-MED 10 mg", "item_group": "Medicine", "stock_uom": "Pcs", "is_stock_item": 1, "has_batch_no": 1,
                                "sales_uom": "Strip", "uoms": [{"uom": "Strip", "conversion_factor": 10}, {"uom": "Box", "conversion_factor": 100}]})
        assert "_error" not in r, r
    ss.manifest_add("Item", MED)
    if not erp.doc("Item", BAND).get("data"):
        r = erp.create("Item", {"item_code": BAND, "item_name": "", "item_group": "Other (non-medicine)", "stock_uom": "Pcs", "is_stock_item": 1,
                                "uoms": [{"uom": "Box", "conversion_factor": 12}]})
        assert "_error" not in r, r
    ss.manifest_add("Item", BAND)
    # a liquid: base unit Bottle, a hand-added Carton row of 24, both boxes left empty (no Pcs or Strip rows)
    if not erp.doc("Item", SYRUP).get("data"):
        r = erp.create("Item", {"item_code": SYRUP, "item_name": "TEST-UNIT-SYRUP 100 ml", "item_group": "Medicine", "stock_uom": "Bottle", "is_stock_item": 1, "has_batch_no": 1,
                                "uoms": [{"uom": "Carton", "conversion_factor": 24}]})
        assert "_error" not in r, r
    ss.manifest_add("Item", SYRUP)


def fill_test_item_boxes() -> None:
    """The test medicine has Strip = 10 and Box = 100 rows: show the same in the two boxes (10 pcs per Strip, 10 Strips per Box)."""
    d = erp.doc("Item", MED)["data"]
    if not d.get("custom_pcs_per_strip") and not d.get("custom_strips_per_box"):
        r = erp.update("Item", MED, {"custom_pcs_per_strip": 10, "custom_strips_per_box": 10})
        assert "_error" not in r, r


def setup_grids_and_labels() -> None:
    for dt in ("Purchase Order Item", "Purchase Receipt Item", "Purchase Invoice Item"):
        sp.ensure_property(dt, "uom", "in_list_view", 1)  # the unit is a column on all three tables
        sp.ensure_property(dt, "conversion_factor", "in_list_view", 0)  # pieces per unit is in the row pop-up on all three (2026-12-04)
        sp.ensure_property(dt, "uom", "label", "Unit")
    sp.ensure_property("Purchase Order Item", "qty", "label", "Qty")
    for dt in ("Purchase Receipt Item", "Purchase Invoice Item"):
        _restore_field("Custom Field", f"{dt}-custom_mrp_strip", "label", "MRP per unit bought")
    _restore_field("Custom Field", "Item-custom_pieces_per_strip", "label", "Pieces per strip (old, not used: see the UOMs tab)")
    _restore_field("Custom Field", "Item-custom_pieces_per_strip", "hidden", 1)


UNIT_FIRST = {"Purchase Order Item": "qty", "Purchase Receipt Item": "custom_paid_qty", "Purchase Invoice Item": "custom_paid_qty",
              "Sales Invoice Item": "qty", "Delivery Note Item": "qty"}  # the Unit goes right before the first quantity field (owner, 2026-12-20)


def setup_unit_before_qty() -> None:
    """The Unit column comes before the quantity column in the item tables. A grid follows the doctype's field order, so 'uom' is moved to sit right before the
    quantity field with a Property Setter 'field_order' (what Customize Form saves when a field is dragged). Re-runnable: changes nothing when already in place.
    Run it LAST: the field order is read from the doctype as it is now, so a field added after this run lands at the end of the table's pop-up.
    Sales Invoice gets the Unit as a column (it had none); Delivery Note's 'UOM' header becomes 'Unit'. Sales Order, Quotation and POS items are not touched."""
    ss.ensure_property("Sales Invoice Item", "uom", "in_list_view", 1, "Check")
    for dt in ("Sales Invoice Item", "Delivery Note Item"):
        ss.ensure_property(dt, "uom", "label", "Unit")
    for dt, first_qty in UNIT_FIRST.items():
        m = erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": dt})
        order = [x["fieldname"] for x in next(d for d in m["docs"] if d["name"] == dt)["fields"]]
        if order.index("uom") != order.index(first_qty) - 1:
            order.remove("uom")
            order.insert(order.index(first_qty), "uom")
            ss.ensure_property(dt, "", "field_order", json.dumps(order))


def setup_unit_boxes() -> None:
    """Two optional whole-number boxes on the Details tab, next to the unit. New fields (the old 'Pieces per strip' is 1.0 on every item and stays hidden)."""
    ss.ensure_custom_field("Item", "custom_pcs_per_strip", fieldtype="Int", label="Pcs per Strip", insert_after="stock_uom",
                           description="Pieces in one Strip. Fills the UOMs table on save. Leave empty if the item has no Strip.")
    ss.ensure_custom_field("Item", "custom_strips_per_box", fieldtype="Int", label="Strips per Box", insert_after="custom_pcs_per_strip",
                           description="Strips in one Box (needs Pcs per Strip). Leave empty if the item has no Box.")


def setup_scripts() -> None:
    sp.setup_client_scripts()  # the bonus/MRP scripts now carry unit_rules.js
    rule = open(UNIT_JS).read()
    for parent in ("Purchase Order", "Purchase Receipt", "Purchase Invoice"):
        ss.ensure_doc("Client Script", f"{T.PREFIX}{parent} units", {"dt": parent, "view": "Form", "enabled": 1, "script": rule + CHECK_JS.replace("DOCTYPE_NAME", parent)})
    ss.ensure_doc("Client Script", ITEM_CS, {"dt": "Item", "view": "Form", "enabled": 1, "script": rule + ITEM_JS})


def setup_report() -> None:
    ss.ensure_doc("Report", REPORT, {"report_name": REPORT, "ref_doctype": "Purchase Receipt", "report_type": "Query Report", "is_standard": "No", "query": _rows_sql(),
                                     "roles": [{"role": r} for r in ("Accounts Manager", "Accounts User", "Purchase Manager", "Stock Manager", "System Manager")]})


RECEIPT_CHECK_JS = """
frappe.ui.form.on('Purchase Receipt', {
  validate(frm) {
    (frm.doc.items || []).forEach(r => {
      const p = zkReceiptRowProblem(r);
      if (p) { frappe.throw(__('Row {0}: {1}', [r.idx, p])); }
    });
  }
});
"""
ORDER_CHECK_JS = """
frappe.ui.form.on('Purchase Order', {
  validate(frm) {
    if (!frm.doc.schedule_date) { frm.doc.schedule_date = zkRequiredBy(frm.doc.schedule_date, frm.doc.transaction_date, frappe.datetime.get_today()); }
    (frm.doc.items || []).forEach(r => { if (!r.schedule_date) { r.schedule_date = frm.doc.schedule_date; } });
  }
});
"""
INVOICE_CHECK_JS = """
frappe.ui.form.on('Purchase Invoice', {
  refresh(frm) { if (!frm.doc.is_return) { frm.set_df_property('bill_no', 'reqd', 1); } },
  validate(frm) {
    if (frm.doc.is_return) { return; }
    const p = zkBillNoProblem(frm.doc.bill_no);
    if (p) { frappe.throw(__(p)); }
  }
});
"""
MISSING_REPORT = T.PREFIX + "Missing purchase details"
MISSING_SQL = """SELECT p.name AS `Document:Data:170`, 'Purchase Receipt' AS `Type:Data:130`, i.idx AS `Row:Int:50`, i.item_code AS `Item:Data:170`,
 CASE WHEN i.custom_expiry_date IS NULL THEN 'No expiry date' ELSE 'No MRP' END AS `Problem:Data:200`
FROM `tabPurchase Receipt` p JOIN `tabPurchase Receipt Item` i ON i.parent = p.name
WHERE p.docstatus < 2 AND i.item_group = 'Medicine' AND (i.custom_expiry_date IS NULL OR IFNULL(i.custom_mrp_strip, 0) <= 0)
UNION ALL
SELECT p.name, 'Purchase Invoice', 0, '', 'No supplier invoice no.' FROM `tabPurchase Invoice` p
WHERE p.docstatus < 2 AND IFNULL(p.bill_no, '') = '' AND IFNULL(p.is_return, 0) = 0"""


def setup_purchase_checks() -> None:
    """The four checks the user asked for (2026-12-04): medicine receipt rows need an expiry date and an MRP, an order fills its own Required By,
    an invoice needs the supplier's bill number. They run in the browser form (API and import can skip them), so a report lists what slipped through."""
    base = open(CHECKS_JS).read()
    for parent, body in (("Purchase Receipt", RECEIPT_CHECK_JS), ("Purchase Order", ORDER_CHECK_JS), ("Purchase Invoice", INVOICE_CHECK_JS)):
        ss.ensure_doc("Client Script", f"{T.PREFIX}{parent} checks", {"dt": parent, "view": "Form", "enabled": 1, "script": base + body})
    ss.ensure_doc("Report", MISSING_REPORT, {"report_name": MISSING_REPORT, "ref_doctype": "Purchase Receipt", "report_type": "Query Report", "is_standard": "No", "query": MISSING_SQL,
                                             "roles": [{"role": r} for r in ("Accounts Manager", "Accounts User", "Purchase Manager", "Stock Manager", "System Manager")]})


def default_sale_units() -> None:
    """Medicines that already have a Strip row and no sale unit get Strip (none today; keeps a re-run right)."""
    for it in erp.get("Item", fields=["name", "sales_uom"], filters=[["item_group", "=", "Medicine"], ["sales_uom", "is", "not set"]], limit_page_length=0)["data"]:
        if "Strip" in {r["uom"] for r in erp.doc("Item", it["name"])["data"]["uoms"]}:
            _restore_field("Item", it["name"], "sales_uom", "Strip")


COUNTER_REPORT = T.PREFIX + "Counter staff not on the POS Profile"
COUNTER_SQL = """SELECT u.name AS `User:Data:220`,
 IF(EXISTS (SELECT 1 FROM `tabHas Role` h2 WHERE h2.parent = u.name AND h2.parenttype = 'User' AND h2.role IN ('Sales Manager', 'System Manager')), 'Yes', 'No') AS `May open or close a POS session:Data:200`,
 'Not on the POS Profile user list: the opening dialog is empty' AS `Problem:Data:380`
FROM tabUser u JOIN `tabHas Role` r ON r.parent = u.name AND r.parenttype = 'User' AND r.role = 'Sales User'
WHERE u.enabled = 1 AND u.name NOT IN ('Administrator', 'Guest')
  AND u.name NOT IN (SELECT pu.user FROM `tabPOS Profile User` pu WHERE pu.parent = '__PROFILE__')
ORDER BY u.name""".replace("__PROFILE__", T.PREFIX + "Counter-1")


def setup_counter_staff_report() -> None:
    ss.ensure_doc("Report", COUNTER_REPORT, {"report_name": COUNTER_REPORT, "ref_doctype": "POS Profile", "report_type": "Query Report", "is_standard": "No", "query": COUNTER_SQL,
                                             "roles": [{"role": r} for r in ("Sales Manager", "System Manager", "Accounts Manager")]})


def _custom_field(name: str, field: str, value) -> None:
    """Change one property of an existing Custom Field (made by the purchasing build); the old value goes to the manifest (undo puts it back)."""
    cur = erp.doc("Custom Field", name)["data"].get(field)
    if (cur or 0) != (value or 0) if isinstance(value, int) else cur != value:
        ss.manifest_restore("Custom Field", name, field, cur)
        r = erp.update("Custom Field", name, {field: value})
        assert "_error" not in r, r


def setup_mrp_columns() -> None:
    """Task 22 (layout only): the MRP typed for the unit bought is a column right after the bill rate on the receipt (editable) and the invoice (read-only,
    copied from the receipt row); not on the purchase order. The receipt table has 9 columns (Task 22b): Warehouse and Pieces-per-unit are not in it
    (they are still in the row's pop-up). Selling-price logic is untouched."""
    for dt in ("Purchase Receipt Item", "Purchase Invoice Item"):
        _custom_field(f"{dt}-custom_mrp_strip", "insert_after", "custom_bill_rate")
        _custom_field(f"{dt}-custom_mrp_piece", "insert_after", "custom_mrp_strip")
        _custom_field(f"{dt}-custom_mrp_strip", "in_list_view", 0)  # MRP is not a column on the receipt (editable) or the invoice (read-only); it lives in the row pop-up (2026-12-04)
    _custom_field("Purchase Invoice Item-custom_mrp_strip", "read_only", 1)
    # The receipt table as the user listed it (2026-12-04): Item Code, Item Name, Batch no., Expiry date, Purchase qty, Bonus qty, Rate, Amount.
    _custom_field("Purchase Receipt Item-custom_bonus_qty", "in_list_view", 1)
    _custom_field("Purchase Receipt Item-custom_shelf_no", "in_list_view", 0)  # Shelf no. is a plain note, not a column (user, 2026-12-04); it stays in the row pop-up
    _custom_field("Purchase Receipt Item-custom_bill_rate", "label", "Rate")
    # Amount stays in the list (the user allowed 9 columns, Task 22b): drop the setter Task 22 first made for it (back to ERPNext's own "shown")
    import urllib.parse
    amount_setter = "Purchase Receipt Item-amount-in_list_view"
    if erp.doc("Property Setter", amount_setter).get("data"):
        erp.call("DELETE", "/api/resource/Property%20Setter/" + urllib.parse.quote(amount_setter))
    m = ss._load()
    if ["Property Setter", amount_setter] in m["created"]:
        m["created"].remove(["Property Setter", amount_setter])
        ss._save(m)
    ss.ensure_property("Purchase Receipt Item", "warehouse", "in_list_view", 1, "Check")  # the user wants the Warehouse as a column (2026-12-04), not the Shelf no.
    ss.ensure_property("Purchase Receipt Item", "warehouse", "label", "Warehouse")
    n = "Purchase Receipt Item-conversion_factor-in_list_view"
    cur = (erp.doc("Property Setter", n).get("data") or {}).get("value")
    if cur != "0":
        if cur is not None:
            ss.manifest_restore("Property Setter", n, "value", cur)
        sp.ensure_property("Purchase Receipt Item", "conversion_factor", "in_list_view", 0)


def apply() -> None:
    erp.login()
    setup_units_and_settings()
    if T.DEMO:
        setup_test_items()
    setup_grids_and_labels()
    setup_unit_boxes()
    setup_mrp_columns()
    if T.DEMO:
        fill_test_item_boxes()
    setup_scripts()
    setup_report()
    setup_purchase_checks()
    setup_counter_staff_report()
    default_sale_units()
    setup_unit_before_qty()  # last: after every step that sets grid columns


if __name__ == "__main__":
    apply()
    print("units setup done")
