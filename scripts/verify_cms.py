"""Checks for the demo site "CMS Construction" (PLAN.md tests T1-T8). On the Mac through cms_all.sh.
  python3 -I scripts/verify_cms.py                    T1 to T8
  python3 -I scripts/verify_cms.py --save-pharmacy    record the pharmacy site BEFORE anything is built (never overwrites)
  python3 -I scripts/verify_cms.py --pharmacy-only    compare the pharmacy site with that record (T2)
The last two only READ site `frontend` through docker exec. They are Mac only.
Live mode (see cms_target.py) checks the empty site over HTTP alone: setup is there, no business record, no docker, no pharmacy record. Whoever runs it compares the other sites' counts."""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
sys.path.insert(1, os.path.join(ROOT, "branding_app", "zunkiree_pharma"))
import erp
import tenant as T
from cms_target import guard, mode
from setup_company import FISCAL_YEARS
from setup_cms import PROJECT_FORMS

CONTAINER = os.environ.get("CONTAINER", "pharma-erp-backend-1")
BEFORE = os.path.expanduser("~/tenant-manifests/pharmacy-before.json")
COUNTED = ("Item", "Customer", "Supplier", "Sales Invoice", "Purchase Order", "Purchase Receipt", "GL Entry", "Company", "User", "Custom Field")
SETTINGS = (("System Settings", "app_name"), ("Website Settings", "app_name"), ("Website Settings", "app_logo"),
            ("Website Settings", "splash_image"), ("Navbar Settings", "app_logo"))
failed = []


def in_site(site, body):
    """Runs `body` inside the site (it must set `out`) and returns `out`."""
    code = "import frappe, json\nfrappe.init(site=%r); frappe.connect()\n%s\nprint('@@' + json.dumps(out, default=str))\n" % (site, body)
    r = subprocess.run(["docker", "exec", "-i", CONTAINER, "bash", "-c", "cd /home/frappe/frappe-bench/sites && ../env/bin/python -"],
                       input=code, capture_output=True, text=True)
    if r.returncode or "@@" not in r.stdout:
        sys.exit(f"reading site {site} failed: " + r.stderr[-400:])
    return json.loads(r.stdout.split("@@")[-1])


def snapshot():
    return in_site("frontend", """out = {"counts": {d: frappe.db.count(d) for d in %r},
 "companies": sorted(frappe.get_all("Company", pluck="name")),
 "fiscal_years": frappe.get_all("Fiscal Year", fields=["name", "year_start_date", "year_end_date"], order_by="name"),
 "settings": {d + "." + f: frappe.db.get_single_value(d, f) for d, f in %r}}""" % (COUNTED, SETTINGS))


def check(label, ok, detail=""):
    print("PASS" if ok else "FAIL", label, "" if ok else detail)
    if not ok:
        failed.append(label)


def pharmacy_unchanged(now):
    before = json.load(open(BEFORE))
    for key in before:
        check(f"T2 pharmacy {key} unchanged", now.get(key) == before[key], f"before {before[key]} now {now.get(key)}")


def rows(doctype, *fields, **kw):
    r = erp.get(doctype, fields=list(fields) or ["name"], limit_page_length=0, **kw)
    assert "_error" not in r, r
    return r["data"]


NO_RECORDS = ("Customer", "Supplier", "Item", "Project", "Purchase Order", "Purchase Receipt", "Purchase Invoice", "Sales Invoice",
              "Payment Entry", "Journal Entry", "Stock Entry", "GL Entry", "Address")


def empty_checks():
    """The live site starts with no business record at all."""
    have = {dt: len(rows(dt)) for dt in NO_RECORDS}
    check("no customer, supplier, item, project, order, invoice, payment or address", not any(have.values()), str({k: n for k, n in have.items() if n}))


def years_check():
    years = {y["name"]: (y["year_start_date"], y["year_end_date"]) for y in rows("Fiscal Year", "name", "year_start_date", "year_end_date")}
    check("T7 fiscal years are the confirmed Nepali ones", years == FISCAL_YEARS, str(years))


def site_checks(live):
    from zunkiree_pharma.bs_dates import ad_to_bs  # needs branding_app/ beside scripts/
    erp.login()
    mine = [c["name"] for c in rows("Company")]
    check("T1 :8081 has only CMS Construction", mine == ["CMS Construction"], str(mine))
    if live:
        print("SKIP T2: compare the read-only counts of the other sites taken before and after")
    else:
        now = snapshot()
        check("T1 the pharmacy has Test Pharmacy", "Test Pharmacy" in now["companies"], str(now["companies"]))
        pharmacy_unchanged(now)

    words = ("generic", "batch", "expiry", "medicine", "mrp", "dda")
    bad = [f["fieldname"] for f in rows("Custom Field", "fieldname", "label", filters=[["dt", "=", "Item"]])
           if any(w in f"{f['fieldname']} {f['label']}".lower() for w in words)]
    items = rows("Item", "name", "item_name", "has_batch_no", "has_expiry_date")
    check("T3 no medicine fields on Item", not bad, str(bad))
    if not live:
        check("T3 demo items have no batch or expiry", bool(items) and not any(i["has_batch_no"] or i["has_expiry_date"] for i in items), str(items))

    wrong = []
    for dt in ("Purchase Order Item", "Purchase Receipt Item", "Purchase Invoice Item", "Quotation Item", "Sales Order Item", "Delivery Note Item", "Sales Invoice Item"):
        m = erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": dt})
        f = {x["fieldname"]: x for x in next(d for d in m["docs"] if d["name"] == dt)["fields"]}
        if f["item_code"]["label"] != "Item Name" or not f["item_name"].get("hidden"):
            wrong.append(dt)
    check("item tables show the Item Name column, not the code", not wrong, str(wrong))

    wrong = []
    for dt in PROJECT_FORMS:
        m = erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": dt})
        f = {x["fieldname"]: x for x in next(d for d in m["docs"] if d["name"] == dt)["fields"]}
        if any(x not in f or f[x].get("hidden") for x in ("accounting_dimensions_section", "project")):
            wrong.append(dt)
    check("Project shows on the buying, selling and stock screens", not wrong, str(wrong))

    html = erp.raw("/login").decode()
    check("T4 login page says CMS Construction", "CMS Construction" in html)
    check("T4 login page has no 'ERPNext' text", "ERPNext" not in html, " | ".join(x.strip()[:120] for x in html.splitlines() if "ERPNext" in x))
    script = erp.raw("/website_script.js").decode()
    check("no old one-site Change script is left", "zk-business" not in script, script[:200])
    start = "https://erp.zunkireelabs.com" if live else os.environ.get("START_PAGE_URL", "?")
    check("sign-in page has the business box settings", f'<div id="zk-business" data-name="cms" data-start="{start}" hidden>' in html)
    logo = erp.doc("Navbar Settings", "Navbar Settings")["data"].get("app_logo")
    check("T4 navbar logo is set", bool(logo), str(logo))
    if live:
        bs = rows("Custom Field", filters=[["dt", "=", "Sales Invoice"], ["fieldname", "=", "custom_bs_date"]])
        check("B.S. date field is on the sales invoice", bool(bs))
        check("Letter Head exists", bool(erp.doc("Letter Head", "CMS Construction").get("data")))
        years_check()
        empty_checks()
        return

    invoices = [erp.doc("Sales Invoice", x["name"])["data"] for x in rows("Sales Invoice", filters=[["docstatus", "=", 1]])]
    check("T5 five submitted sales invoices", len(invoices) == 5, str(len(invoices)))
    wrong = [(d["name"], d["net_total"], d["total_taxes_and_charges"], d["grand_total"]) for d in invoices
             if d["total_taxes_and_charges"] != round(d["net_total"] * 0.13, 2) or d["grand_total"] != d["net_total"] + d["total_taxes_and_charges"]]
    check("T5 13% VAT on every invoice", bool(invoices) and not wrong, str(wrong))
    gl = rows("GL Entry", "voucher_type", "account", "debit", "credit", filters=[["is_cancelled", "=", 0]])
    dr, cr = round(sum(g["debit"] for g in gl), 2), round(sum(g["credit"] for g in gl), 2)
    check("T5 ledger balances", dr == cr > 0, f"{dr} {cr}")
    vat = round(sum(g["credit"] for g in gl if g["voucher_type"] == "Sales Invoice" and g["account"].startswith("VAT")), 2)
    check("T5 VAT account holds the invoices' VAT", vat == round(sum(d["total_taxes_and_charges"] for d in invoices), 2), str(vat))
    if invoices:
        d = invoices[0]
        check("T6 B.S. date on every invoice", all(x.get("custom_bs_date") and x["custom_bs_date"] == ad_to_bs(x["posting_date"]) for x in invoices),
              str([(x["posting_date"], x.get("custom_bs_date")) for x in invoices]))
        r = erp.call("GET", "/api/method/frappe.www.printview.get_html_and_style",
                     params={"doc": "Sales Invoice", "name": d["name"], "print_format": "Standard", "letterhead": "CMS Construction"})
        printed = (r.get("message") or {}).get("html", "")
        check("T6 printed invoice has the logo", "zunkiree-logo-main" in printed, str(r.get("msg", "")))
        check("T6 printed invoice has Date (B.S.)", "Date (B.S.)" in printed)

    years_check()

    suppliers = [x["supplier_name"] for x in rows("Supplier", "supplier_name")]
    customers = [x["customer_name"] for x in rows("Customer", "customer_name")]
    projects = [x["project_name"] for x in rows("Project", "project_name")]
    named = suppliers + customers + projects + [i["name"] for i in items] + [i["item_name"] for i in items] + [
        x["name"] for dt in ("Account", "POS Profile", "Letter Head") for x in rows(dt)]
    check("T8 demo data is there", (len(suppliers), len(customers), len(projects), len(items)) == (3, 3, 3, 7),
          str((len(suppliers), len(customers), len(projects), len(items))))
    dummy = [n for n in named if any(w in n.lower() for w in ("test", "dummy", "demo", "sample"))]
    check("T8 no name looks like dummy data", not dummy, str(dummy))
    long = [i["name"] for i in items if len(i["name"]) > 10 or i["name"] == i["item_name"]]
    check("T8 items have short codes and separate names", not long, str(long))
    check("T8 Letter Head exists", bool(erp.doc("Letter Head", "CMS Construction").get("data")))
    codes = {i["name"] for i in items}
    for dt, party, allowed in (("Purchase Order", "supplier", suppliers), ("Purchase Receipt", "supplier", suppliers), ("Sales Invoice", "customer", customers)):
        docs = [erp.doc(dt, x["name"])["data"] for x in rows(dt)]
        check(f"T8 {dt} uses only these parties and items",
              bool(docs) and all(d[party] in allowed and all(i["item_code"] in codes for i in d["items"]) for d in docs), str(len(docs)))
    check("T8 no Address records", not rows("Address"))


if __name__ == "__main__":
    flags = ("--save-pharmacy", "--pharmacy-only")
    if any(f in sys.argv for f in flags) and (mode(os.environ) == "live" or os.environ.get("ERP_HOST")):
        sys.exit("REFUSED: the pharmacy record is for the Mac only")
    if "--save-pharmacy" in sys.argv:
        if os.path.exists(BEFORE):
            sys.exit(f"{BEFORE} already exists: not overwritten")
        data = snapshot()
        os.makedirs(os.path.dirname(BEFORE), exist_ok=True)
        with open(BEFORE, "x") as f:
            json.dump(data, f, indent=1)
        print("saved", BEFORE, data["counts"])
    elif "--pharmacy-only" in sys.argv:
        pharmacy_unchanged(snapshot())
    else:
        site_checks(guard() == "live")
    sys.exit(f"{len(failed)} FAILED" if failed else 0)
