"""READ-ONLY list of how the site "CMS Construction" is set up, one sorted line per setting, so two sites can be compared with `diff`.
  python3 -I scripts/cms_inventory.py > inventory.txt      (Mac or live, see cms_target.py; reads over HTTP only, writes nothing)
Business records are only counted. Dates, child-row ids and anything that looks like a secret are left out."""
import hashlib, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp
from cms_target import guard

CONFIG = ("Company", "Fiscal Year", "Account", "Cost Center", "Warehouse", "Item Group", "UOM", "Supplier Group", "Customer Group", "Territory",
          "Project Type", "Activity Type", "Mode of Payment", "Price List", "POS Profile", "Payment Term", "Payment Terms Template", "Tax Category",
          "Sales Taxes and Charges Template", "Purchase Taxes and Charges Template", "Item Tax Template", "Tax Withholding Category",
          "Custom Field", "Property Setter", "Custom DocPerm", "Role", "Role Profile", "Module Profile", "Workflow", "Client Script", "Server Script",
          "Notification", "Translation", "List View Settings", "Workspace", "Workspace Sidebar", "Custom Sidebar", "Desktop Icon", "Letter Head")
SINGLES = ("System Settings", "Website Settings", "Navbar Settings", "Print Settings", "Global Defaults", "Stock Settings", "Buying Settings",
           "Selling Settings", "Accounts Settings", "Projects Settings", "Website Script")
COUNTED = ("Customer", "Supplier", "Item", "Project", "Purchase Order", "Purchase Receipt", "Purchase Invoice", "Quotation", "Sales Order",
           "Delivery Note", "Sales Invoice", "Payment Entry", "Journal Entry", "Stock Entry", "Material Request", "Timesheet", "Asset", "GL Entry", "Address", "Contact")
# only our own or hand-made ones: the standard ones come with the apps
FILTERED = {"Report": [["is_standard", "=", "No"]], "Print Format": [["standard", "=", "No"]], "DocType": [["custom", "=", 1]]}
USER_FIELDS = ("enabled", "user_type", "role_profile_name", "module_profile", "roles", "block_modules")
SKIP = {"name", "owner", "creation", "modified", "modified_by", "idx", "docstatus", "doctype", "parent", "parentfield", "parenttype", "lft", "rgt", "old_parent"}
SECRET = ("password", "secret", "api_key", "token", "private_key")


def flat(value, path=""):
    """(path, value) for every filled field; long text becomes a fingerprint."""
    if isinstance(value, dict):
        for k in sorted(value):
            if k not in SKIP and not k.startswith("_") and not any(w in k for w in SECRET):
                yield from flat(value[k], f"{path}.{k}" if path else k)
    elif isinstance(value, list):
        for i, row in enumerate(value):
            yield from flat(row, f"{path}[{i}]")
    elif value not in (None, ""):
        if isinstance(value, str) and len(value) > 200:
            value = f"<{len(value)} characters {hashlib.sha1(value.encode()).hexdigest()[:12]}>"
        yield path, value


def names(doctype, filters=None):
    r = erp.get(doctype, fields=["name"], limit_page_length=0, **({"filters": filters} if filters else {}))
    if "_error" in r:
        return None
    return [x["name"] for x in r["data"]]


def records(doctype, fields=None):
    have = names(doctype, FILTERED.get(doctype))
    if have is None:
        return [f"{doctype} | NOT AVAILABLE"]
    out = []
    for name in have:
        d = erp.doc(doctype, name)["data"]
        key = str(name)
        if doctype == "Custom DocPerm":  # its id is random: say what it is about instead
            key = f"{d.get('parent')} / {d.get('role')} / level {d.get('permlevel', 0)}"
        if fields:
            d = {k: d.get(k) for k in fields}
            d = {k: sorted((r.get("role") or r.get("module") or "") for r in v) if isinstance(v, list) else v for k, v in d.items()}
        elif doctype == "Custom DocPerm":
            d = {k: v for k, v in d.items() if k not in ("role", "permlevel")} | {"doctype_name": d.get("parent")}
        out += [f"{doctype} | {key} | {p} = {json.dumps(v)}" for p, v in flat(d)]
    return sorted(out)


def lines():
    out = []
    for doctype in CONFIG + tuple(FILTERED):
        out += records(doctype)
    out += records("User", USER_FIELDS)
    for doctype in SINGLES:
        d = erp.doc(doctype, doctype).get("data")
        out += [f"{doctype} | {p} = {json.dumps(v)}" for p, v in flat(d)] if d else [f"{doctype} | NOT AVAILABLE"]
    for doctype in COUNTED:
        have = names(doctype)
        out.append(f"COUNT | {doctype} = {'NOT AVAILABLE' if have is None else len(have)}")
    return sorted(out)


if __name__ == "__main__":
    guard()
    erp.login()
    print("\n".join(lines()))
