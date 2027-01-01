"""Per-site settings kept in the repo (tenant_settings.json) and applied by every deploy. Only listed sites are changed.

On the server, after the backup and migrate: scripts/apply_tenant_settings.sh. By hand, inside the backend container:
  bench --site X execute zunkiree_pharma.tenant_settings.apply --kwargs "{'dry_run': 1}"   # say what would change
  bench --site X execute zunkiree_pharma.tenant_settings.undo                              # back to the values from before
Undo lasts until the next deploy unless the site is also taken out of tenant_settings.json.
No admin password: this works on the database directly. frappe is imported inside functions so CI can read the list."""
import json, os

FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "tenant_settings.json")
MANIFEST = "zk_tenant_settings.json"  # in sites/<site>/private: the values from before the first change
PROJECT_FORMS = ("Sales Invoice", "Sales Invoice Item", "Sales Order", "Sales Order Item", "Purchase Order", "Purchase Order Item",
                 "Purchase Receipt", "Purchase Receipt Item", "Purchase Invoice", "Purchase Invoice Item", "Stock Entry", "Stock Entry Detail")
FIELD = "accounting_dimensions_section"
BOX_KEYS = ("business_name", "start_page_url")  # the sign-in page's "Change" box


def load(path=FILE):
    with open(path) as f:
        data = json.load(f)
    for site, want in data.items():
        unknown = set(want) - {"site_config", "show_project"}
        unknown |= {k for k in want.get("site_config", {}) if not k.startswith("zk_") and k not in BOX_KEYS}
        if unknown:
            raise ValueError(f"{site}: not allowed in {os.path.basename(path)}: {sorted(unknown)}")
    return data


def _setter(dt):
    return f"{dt}-{FIELD}-hidden"


def _site_config():
    import frappe
    with open(frappe.get_site_path("site_config.json")) as f:
        return json.load(f)


def _read_manifest(path):
    if not os.path.exists(path):
        return {"site_config": {}, "setters": []}
    with open(path) as f:
        return json.load(f)


def _set_hidden(name, value):
    import frappe
    doc = frappe.get_doc("Property Setter", name)
    doc.value = value
    doc.save(ignore_permissions=True)


def apply(dry_run=0):
    import frappe
    want = load().get(frappe.local.site)
    if not want:
        print(f"{frappe.local.site}: not listed, nothing done")
        return
    have = _site_config()
    config = {k: v for k, v in want.get("site_config", {}).items() if have.get(k) != v}
    # ERPNext hides the Project / Cost Center section on every new site while Accounting Dimensions is off
    forms = PROJECT_FORMS if want.get("show_project") else ()
    setters = [_setter(dt) for dt in forms if str(frappe.db.get_value("Property Setter", _setter(dt), "value") or "0") != "0"]
    print(f"{frappe.local.site}: {'would change' if dry_run else 'changing'} {len(config)} setting(s) and {len(setters)} screen(s)",
          *config, *setters, sep="\n  ")
    if dry_run:
        return
    if config or setters:
        path = frappe.get_site_path("private", MANIFEST)
        before = _read_manifest(path)
        for key in config:
            before["site_config"].setdefault(key, have.get(key))
        before["setters"] += [n for n in setters if n not in before["setters"]]
        with open(path, "w") as f:  # written before the change, so a stopped run can still be undone
            json.dump(before, f, indent=1)
    from frappe.installer import update_site_config
    for key, value in config.items():
        update_site_config(key, value)
    for name in setters:
        _set_hidden(name, "0")
    frappe.db.commit()
    for dt in forms:
        frappe.clear_cache(doctype=dt)
        field = frappe.get_meta(dt).get_field(FIELD)
        if not field or int(field.hidden or 0):
            raise RuntimeError(f"{frappe.local.site}: Project is still not shown on {dt}")


def undo():
    import frappe
    from frappe.installer import update_site_config
    path = frappe.get_site_path("private", MANIFEST)
    if not os.path.exists(path):
        print("nothing recorded, nothing changed")
        return
    before = _read_manifest(path)
    for key, value in before["site_config"].items():
        update_site_config(key, "None" if value is None else value)  # "None" removes the key
    for name in before["setters"]:
        _set_hidden(name, "1")
    frappe.db.commit()
    frappe.clear_cache()
    if os.path.exists(path):
        os.remove(path)
    print("put back as before; the next deploy applies the list again while the site is in it")


if __name__ == "__main__":
    print(*load())
