"""Branding, B.S. date fields and Letter Head of the site "CMS Construction"; on the Mac also the demo records (the live site gets none).
On the Mac through cms_all.sh, on the live server after setup_company.py and setup_fiscal_years.py. cms_target.py says where it may run.
All parties, projects and amounts are invented; they carry no TEST- prefix because the owner wants the demo to look real (this site only).
Re-runnable: every record is looked up before it is created. No medicine, batch or expiry fields; no module is hidden."""
import datetime, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp
import tenant as T
import setup_branding as sb
import setup_selling as ss
import setup_purchasing as sp
from cms_target import guard

LETTER_HEAD = "CMS Construction"
APARTMENT, SCHOOL, HOTEL = "Shanti Nagar Apartment - Block A", "Lumbini Valley School - Classroom Block", "Lakeside Hotel Extension"
HIMAL, BAGMATI, KOSHI = "Himal Building Suppliers Pvt. Ltd.", "Bagmati Steel Traders", "Koshi Sand and Aggregate Suppliers"
CLIENTS = {APARTMENT: "Shanti Nagar Housing Cooperative", SCHOOL: "Lumbini Valley School", HOTEL: "Pokhara Lakeside Hotel Pvt. Ltd."}
CEMENT, STEEL, SAND, GRAVEL, BRICK = "CEM-OPC53", "STL-TMT12", "AGG-SAND", "AGG-20MM", "BRK-MM"
CIVIL, STRUCTURE = "SRV-CIVIL", "SRV-STRUCT"
# code (short and permanent): (name people read, group, unit, kept in stock)
ITEMS = {CEMENT: ("OPC Cement 53 Grade - 50 kg Bag", "Raw Material", "Nos", 1), STEEL: ("TMT Steel Bar 12 mm", "Raw Material", "Kg", 1),
         SAND: ("River Sand", "Raw Material", "Cubic Meter", 1), GRAVEL: ("Crushed Aggregate 20 mm", "Raw Material", "Cubic Meter", 1),
         BRICK: ("Machine Made Brick", "Raw Material", "Nos", 1), CIVIL: ("Civil Works - Running Bill", "Services", "Nos", 0),
         STRUCTURE: ("Structural Works - Running Bill", "Services", "Nos", 0)}
# (order date, supplier, project, lines of (item, qty, rate), receipt date or None while still awaited)
ORDERS = (("2026-08-05", HIMAL, APARTMENT, ((CEMENT, 800, 750),), "2026-08-09"),
          ("2026-09-10", BAGMATI, APARTMENT, ((STEEL, 6500, 105),), "2026-09-15"),
          ("2026-10-22", KOSHI, SCHOOL, ((SAND, 60, 3200), (GRAVEL, 85, 3500)), "2026-10-27"),
          ("2026-11-18", HIMAL, HOTEL, ((BRICK, 30000, 18), (CEMENT, 350, 760)), "2026-11-23"),
          ("2026-12-20", BAGMATI, HOTEL, ((STEEL, 3000, 108),), None))
# (bill date, project, work item, amount before VAT, paid on or None while still due)
BILLS = (("2026-09-15", APARTMENT, CIVIL, 1850000, "2026-10-08"),
         ("2026-10-18", SCHOOL, CIVIL, 975000, "2026-11-12"),
         ("2026-11-20", APARTMENT, STRUCTURE, 2400000, "2026-12-15"),
         ("2026-12-10", HOTEL, CIVIL, 1250000, None),
         ("2026-12-24", SCHOOL, STRUCTURE, 680000, None))


def ok(r):
    assert "_error" not in r, r
    return r


def branding():
    url = sb.ensure_logo("assets/logo-main.png")
    sb._set("System Settings", {"app_name": T.COMPANY})
    sb._set("Website Settings", {"app_name": T.COMPANY, "app_logo": url, "favicon": url, "title_prefix": T.COMPANY, "splash_image": url,
                                  "footer_powered": T.COMPANY})  # replaces ERPNext's "Powered by" line on the login and web pages
    nav = erp.doc("Navbar Settings", "Navbar Settings")["data"]
    ss.manifest_restore("Navbar Settings", "Navbar Settings", "app_logo", nav.get("app_logo"))
    ss.manifest_restore("Navbar Settings", "Navbar Settings", "help_dropdown", nav.get("help_dropdown", []))
    ok(erp.update("Navbar Settings", "Navbar Settings", {"app_logo": url, "help_dropdown": [{**r, "hidden": 1} for r in nav.get("help_dropdown", [])]}))
    sb.hide_home_onboarding_card()
    return url


SIGN_IN_JS = """// the business's name with "Change", above the sign-in fields. Found by the form, not the address: the sign-in page also answers on "/".
const fields = document.querySelector("section.for-login .page-card-body");
if (fields) {
  const box = document.createElement("div"), tick = document.createElement("span"), name = document.createElement("strong"), change = document.createElement("a");
  box.className = "zk-business";
  box.style.cssText = "display:flex;align-items:center;gap:10px;padding:12px 14px;border:1px solid #dcdce0;border-radius:10px;background:#f7f7f8";
  tick.textContent = "\\u2713";
  tick.setAttribute("aria-hidden", "true");
  name.textContent = %(name)s;
  change.textContent = "Change";
  change.href = %(start)s;
  change.style.cssText = "margin-left:auto;text-decoration:underline";
  box.append(tick, name, change);
  fields.prepend(box);
  // after sign-in go straight to Setup Home: without this the apps screen shows for a moment and brand.js then moves on.
  // shortcut: everyone lands there (brand.js would send a counter-only user to POS); revisit when this site gets such users
  const address = new URL(location.href);
  if (!address.searchParams.get("redirect-to")) {
    address.searchParams.set("redirect-to", "/desk/setup/home");
    history.replaceState(null, "", address);
  }
}"""


def change_business_link():
    """The sign-in page shows which business this is, with a "Change" link back to the shared start page. Website Script is per site: no other business is touched."""
    sb._set("Website Script", {"javascript": SIGN_IN_JS % {"name": json.dumps(T.COMPANY), "start": json.dumps(os.environ["START_PAGE_URL"])}})


def letter_head(url):
    if not erp.doc("Letter Head", LETTER_HEAD).get("data"):
        ok(erp.create("Letter Head", {"letter_head_name": LETTER_HEAD, "source": "HTML", "is_default": 1,
                                      "content": f'<div><img src="{url}" style="max-height:80px"> <b>{T.COMPANY}</b></div>'}))
    ok(erp.update("Company", T.COMPANY, {"default_letter_head": LETTER_HEAD}))


ITEM_TABLES = ("Purchase Order Item", "Purchase Receipt Item", "Purchase Invoice Item",
               "Quotation Item", "Sales Order Item", "Delivery Note Item", "Sales Invoice Item")


def item_names_in_tables():
    """Item tables and pickers show the Item Name, not the code (as on the pharmacy site; brand.js in the branding app drops the code from the cell)."""
    sp.ensure_property("Item", "", "title_field", "item_name")
    sp.ensure_property("Item", "", "show_title_field_in_link", 1)
    for dt in ITEM_TABLES:
        sp.ensure_property(dt, "item_code", "label", "Item Name")  # this column is the item picker; it now lists and shows names
        sp.ensure_property(dt, "item_name", "in_list_view", 0)
        sp.ensure_property(dt, "item_name", "reqd", 0)  # ERPNext refuses a field that is both hidden and mandatory; it still fills from the item
        sp.ensure_property(dt, "item_name", "hidden", 1)


PROJECT_FORMS = ("Sales Invoice", "Sales Invoice Item", "Sales Order", "Sales Order Item", "Purchase Order", "Purchase Order Item",
                 "Purchase Receipt", "Purchase Receipt Item", "Purchase Invoice", "Purchase Invoice Item", "Stock Entry", "Stock Entry Detail")


def project_list():
    """Which hidden settings show_project() changed. Its own file, so undoing it (or undo_purchasing.py) touches nothing else."""
    return os.environ["PURCHASING_MANIFEST"] + ".project"


def changed_setters():
    if not os.path.exists(project_list()):
        return []
    with open(project_list()) as f:
        return json.load(f)


def show_project():
    """Project and Cost Center on the buying, selling and stock screens: CMS bills and costs by project.
    ERPNext hides the section on every new site (Accounts Settings > Enable Accounting Dimensions is off).
    Only these screens are shown. Undo: setup_cms.py --undo-project"""
    changed = changed_setters()
    for dt in PROJECT_FORMS:
        name = f"{dt}-accounting_dimensions_section-hidden"
        have = erp.doc("Property Setter", name).get("data")
        if have and have["value"] != "0":
            if name not in changed:  # written before the change, so a stopped run can still be undone
                changed.append(name)
                with open(project_list(), "w") as f:
                    json.dump(changed, f, indent=1)
            ok(erp.update("Property Setter", name, {"value": "0"}))


def undo_project():
    for name in changed_setters():
        ok(erp.update("Property Setter", name, {"value": "1"}))
    if os.path.exists(project_list()):
        os.remove(project_list())
    print("Project section hidden again as before")


def find(doctype, *filters):
    return ok(erp.get(doctype, fields=["name", "docstatus"], filters=list(filters)))["data"]


def submitted(doctype, filters, make):
    """The record matching `filters`: created if missing, submitted if still a draft."""
    have = find(doctype, *filters, ["docstatus", "<", 2])
    d = have[0] if have else ok(erp.create(doctype, make()))["data"]
    if not d["docstatus"]:
        ok(erp.submit(doctype, d["name"]))
    return d["name"]


def later(date, days):
    return (datetime.date.fromisoformat(date) + datetime.timedelta(days=days)).isoformat()


def mapped(method, **args):
    """A new document ERPNext fills from another one (receipt from order, payment from invoice); not saved yet."""
    return ok(erp.call("POST", "/api/method/" + method, args))["message"]


def records():
    wh = f"Stores - {T.ABBR}"
    for name in (HIMAL, BAGMATI, KOSHI):
        if not find("Supplier", ["supplier_name", "=", name]):
            ok(erp.create("Supplier", {"supplier_name": name}))
    for name in CLIENTS.values():
        if not find("Customer", ["customer_name", "=", name]):
            ok(erp.create("Customer", {"customer_name": name, "customer_type": "Company"}))
    projects = {}
    for title in CLIENTS:
        have = find("Project", ["project_name", "=", title])
        projects[title] = have[0]["name"] if have else ok(erp.create("Project", {
            "project_name": title, "company": T.COMPANY, "customer": CLIENTS[title]}))["data"]["name"]
    for code, (name, group, uom, stock) in ITEMS.items():
        if not erp.doc("Item", code).get("data"):
            ok(erp.create("Item", {"item_code": code, "item_name": name, "item_group": group, "stock_uom": uom, "is_stock_item": stock}))

    for day, supplier, project, lines, received in ORDERS:
        po = submitted("Purchase Order", [["supplier", "=", supplier], ["transaction_date", "=", day]], lambda: {
            "supplier": supplier, "company": T.COMPANY, "transaction_date": day, "schedule_date": later(day, 7),
            "items": [{"item_code": c, "qty": q, "rate": r, "warehouse": wh, "schedule_date": later(day, 7), "project": projects[project]}
                      for c, q, r in lines]})
        if received:
            submitted("Purchase Receipt", [["supplier", "=", supplier], ["posting_date", "=", received]], lambda: {
                **mapped("erpnext.buying.doctype.purchase_order.purchase_order.make_purchase_receipt", source_name=po),
                "set_posting_time": 1, "posting_date": received})

    template = ok(erp.doc("Sales Taxes and Charges Template", f"Nepal Tax - {T.ABBR}"))["data"]
    for day, project, work, amount, paid in BILLS:
        client = CLIENTS[project]
        # setting taxes_and_charges over REST does not fill the tax rows (HANDOFF gotcha 4)
        bill = submitted("Sales Invoice", [["customer", "=", client], ["posting_date", "=", day]], lambda: {
            "customer": client, "company": T.COMPANY, "project": projects[project], "set_posting_time": 1, "posting_date": day,
            "due_date": later(day, 30), "taxes_and_charges": template["name"],
            "taxes": [{k: t[k] for k in ("charge_type", "account_head", "description", "rate")} for t in template["taxes"]],
            "items": [{"item_code": work, "qty": 1, "rate": amount}]})
        if paid:
            submitted("Payment Entry", [["party", "=", client], ["posting_date", "=", paid]], lambda: {
                **mapped("erpnext.accounts.doctype.payment_entry.payment_entry.get_payment_entry", dt="Sales Invoice", dn=bill),
                "posting_date": paid, "paid_to": f"Bank - {T.ABBR}", "reference_no": "Bank transfer", "reference_date": paid})


def manifests():
    """The shared helpers write undo lists and need the files to exist. Set explicitly: the default folder (scripts/) is read-only on the server."""
    paths = [os.environ.get(k) for k in ("SELLING_MANIFEST", "PURCHASING_MANIFEST")]
    if not all(paths):
        sys.exit("REFUSED: set SELLING_MANIFEST and PURCHASING_MANIFEST (undo lists, outside the repo)")
    for path in paths:
        if not os.path.exists(path):
            os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
            with open(path, "w") as f:
                json.dump({"created": [], "restore": [], "reset_perms": []}, f)


def main():
    mode = guard()
    manifests()
    erp.login()
    if "--undo-project" in sys.argv:
        return undo_project()
    url = branding()
    sp.setup_bs_fields()  # the ONLY thing used from the pharmacy's purchasing setup; before the records, so they get their B.S. dates
    if mode == "mac":  # live: no one-site "Change" box (it also forces redirect-to); a box for every business comes later
        change_business_link()
    item_names_in_tables()
    show_project()
    letter_head(url)
    if mode == "mac":  # live starts with no business records at all (owner, 2026-12-31): the construction setup comes separately
        records()
    print("demo site ready" if mode == "mac" else "site ready, with no business records")


if __name__ == "__main__":
    main()
