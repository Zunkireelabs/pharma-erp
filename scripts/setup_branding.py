"""Applies the product name and logo from scripts/brand.json (two values: name, logo) to System, Website and Navbar Settings, and hides the
Help menu. Re-runnable: change brand.json, run `python3 -I scripts/setup_branding.py`. Old values are recorded in selling_manifest.json (restore).
It does NOT change the user's navigation mode (Desktop Settings stays 'Apps'): the apps-screen tiles 'ERPNext' and 'Framework' come from
the apps' own code in that mode and cannot be renamed by a setting (see the ledger)."""
import os, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import json
import erp
import setup_selling as ss

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
BRAND = os.path.join(HERE, "brand.json")


def _set(doctype, fields):
    """Update a Single doctype's fields, remembering each old value the first time."""
    cur = erp.doc(doctype, doctype)["data"]
    for k in fields:
        ss.manifest_restore(doctype, doctype, k, cur.get(k))
    r = erp.update(doctype, doctype, fields)
    assert "_error" not in r, r


def ensure_logo(logo_rel):
    """Uploads the logo (SVG or PNG: any image, as bytes) as a public File and returns its URL. Same name and same bytes: reused; changed bytes: replaced.
    A PNG (not an SVG wrapper) because every browser accepts a PNG favicon, e-mail programs block SVG, and Frappe serves it as image/png."""
    import base64
    data = open(os.path.join(ROOT, logo_rel), "rb").read()
    fname = "zunkiree-" + os.path.basename(logo_rel)
    for f in erp.get("File", fields=["name", "file_url"], filters=[["file_name", "=", fname], ["is_private", "=", 0]])["data"]:
        try:
            same = urllib.request.urlopen(erp.BASE + f["file_url"], timeout=20).read() == data
        except Exception:
            same = False
        if same:
            ss.manifest_add("File", f["name"])
            return f["file_url"]
        erp.call("DELETE", "/api/resource/File/" + f["name"])
    r = erp.create("File", {"file_name": fname, "content": base64.b64encode(data).decode("ascii"), "decode": 1, "is_private": 0})
    assert "_error" not in r, r
    ss.manifest_add("File", r["data"]["name"])
    return r["data"]["file_url"]


def record_generated_icons():
    """Trying the 'Desktop Icons' navigation mode generated 36 Desktop Icon records (none existed before; the mode was put back to 'Apps').
    They are listed in the manifest so undo removes them. Not deleted here."""
    for r in erp.get("Desktop Icon", fields=["name"], limit_page_length=2000)["data"]:
        ss.manifest_add("Desktop Icon", r["name"])


def hide_home_onboarding_card():
    """ERPNext's onboarding cards ("Get to know ERPNext", "Get your books ready", ...) carry tutorial videos from ERPNext's own trainer (YouTube links,
    the ERPNext logo). The client must not see them: (1) every Module Onboarding is marked complete, which removes the card (the Home workspace is a
    standard one and cannot be edited), and (2) the video links of the onboarding steps are blanked, so no ERPNext video can show even if a card
    comes back. Old values are kept in the manifest; undo puts them back. ERPNext's `migrate` may re-sync standard records: re-run setup after it."""
    for o in erp.get("Module Onboarding", fields=["name", "is_complete"], limit_page_length=200)["data"]:
        if not o["is_complete"]:
            ss.manifest_restore("Module Onboarding", o["name"], "is_complete", 0)
            r = erp.update("Module Onboarding", o["name"], {"is_complete": 1})
            assert "_error" not in r, r
    for s in erp.get("Onboarding Step", fields=["name", "video_url", "intro_video_url"], limit_page_length=500)["data"]:
        for field in ("video_url", "intro_video_url"):
            if s.get(field):
                ss.manifest_restore("Onboarding Step", s["name"], field, s[field])
                r = erp.update("Onboarding Step", s["name"], {field: ""})
                assert "_error" not in r, r


def _site_dock_layer(app, hide):
    """The app's own dock is read-only ("can only be authored in developer mode"); the site's layer of it is a Dock record (standard 0, no user) whose rows
    state the arrangement: the same items in the same order, with only the named ones hidden. In the manifest; undo deletes it and they return."""
    base = erp.doc("Dock", app)["data"]["items"]
    rows = [{"link_type": i["link_type"], "link_to": i["link_to"], "hidden": 1 if (i["link_to"] in hide or i.get("hidden")) else 0} for i in base]
    ex = erp.get("Dock", fields=["name"], filters=[["app", "=", app], ["standard", "=", 0], ["user", "=", ""]])["data"]
    if ex:
        r = erp.update("Dock", ex[0]["name"], {"items": rows})
        name = ex[0]["name"]
    else:
        r = erp.create("Dock", {"app": app, "user": "", "standard": 0, "items": rows})
        name = r.get("data", {}).get("name")
    assert "_error" not in r, r
    ss.manifest_add("Dock", name)


def hide_flow_from_navigation():
    """The unused 'Flow' button's dock entry (Frappe's dock) is hidden for everyone (the button itself is hidden by the branding app's CSS)."""
    _site_dock_layer("frappe", {"Flow"})


def hide_manufacturing_module():
    """The shop is a retailer: the Manufacturing, Projects and Quality modules are taken off the navigation bar for everyone (ERPNext's dock, site layer;
    the user's decision, 2026-12-03). Setup, Accounts, Selling, Buying, Stock and Assets stay (Assets waits for the accountant). Only the navigation
    entry is hidden: nothing is deleted or blocked."""
    _site_dock_layer("erpnext", {"Manufacturing", "Projects", "Quality"})


def add_manufacturer_links():
    """The Manufacturer list is not linked in any sidebar. ERPNext allows ONE customization per module, so the link is added to the site's existing Custom
    Sidebar of Stock and of Buying (their old rows are kept in the manifest; undo puts them back), or a new record is made when a module has none.
    The Stock sidebar also gets 'Quality Inspection' hidden (the Quality module is hidden)."""
    wanted = {"Stock": [{"type": "Link", "label": "Manufacturer", "link_type": "DocType", "link_to": "Manufacturer", "hidden": 0, "added": 1, "open_in_new_tab": 0},
                        {"type": "Link", "label": "Quality Inspection", "link_type": "DocType", "link_to": "Quality Inspection", "hidden": 1}],
              "Buying": [{"type": "Link", "label": "Manufacturer", "link_type": "DocType", "link_to": "Manufacturer", "hidden": 0, "added": 1, "open_in_new_tab": 0}]}
    for module, rows in wanted.items():
        ex = erp.get("Custom Sidebar", fields=["name"], filters=[["module", "=", module], ["user", "=", ""]])["data"]
        if ex:
            d = erp.doc("Custom Sidebar", ex[0]["name"])["data"]
            have = {(i.get("link_to"), int(i.get("hidden") or 0), int(i.get("added") or 0)) for i in d["sidebar_items"] if not (i.get("link_to") == "Manufacturer" and i.get("open_in_new_tab"))}
            add = [r for r in rows if (r["link_to"], r["hidden"], r["added"] if "added" in r else 0) not in have]
            if add:
                ss.manifest_restore("Custom Sidebar", ex[0]["name"], "sidebar_items", d["sidebar_items"])
                keep = [i for i in d["sidebar_items"] if not (i.get("link_to") == "Manufacturer" and not i.get("added"))]  # drop the earlier, ineffective Manufacturer row
                r = erp.update("Custom Sidebar", ex[0]["name"], {"sidebar_items": keep + add})
                assert "_error" not in r, r
        else:
            r = erp.create("Custom Sidebar", {"module": module, "user": "", "sidebar_items": rows})
            assert "_error" not in r, r
            ss.manifest_add("Custom Sidebar", r["data"]["name"])


def hide_integrations_sidebar():
    """Setup sidebar: the 'Integrations' heading and its 7 links (call logs, telephony, code lists) mean nothing to a pharmacy, so they are hidden for
    everyone with a Custom Sidebar layer (nothing deleted; undo removes the layer)."""
    rows = [{"type": "Section Break", "label": "Integrations", "hidden": 1}] + [
        {"type": "Link", "label": n, "link_type": "DocType", "link_to": n, "hidden": 1}
        for n in ("Incoming Call Settings", "Voice Call Settings", "Call Log", "Telephony Call Type", "Communication Medium", "Code List", "Common Code")]
    ex = erp.get("Custom Sidebar", fields=["name"], filters=[["module", "=", "Setup"], ["user", "=", ""]])["data"]
    if ex:
        r = erp.update("Custom Sidebar", ex[0]["name"], {"sidebar_items": rows})
    else:
        r = erp.create("Custom Sidebar", {"module": "Setup", "user": "", "sidebar_items": rows})
        if "_error" not in r:
            ss.manifest_add("Custom Sidebar", r["data"]["name"])
    assert "_error" not in r, r


def hide_item_manufacturing_tab():
    """The Item form's 'Manufacturing' tab (BOM, subcontracting, 'include in manufacturing') is hidden. Its one useful field for a retailer, the Manufacturer
    Part No., is moved next to the Manufacturer on the Details tab (field order Property Setter; old order kept in the manifest). The Manufacturer field
    already sits on the Details tab."""
    ss.ensure_property("Item", "manufacturing", "hidden", 1)
    ss.ensure_property("Item", "quality_tab", "hidden", 1)  # the Quality tab (inspection fields), since the Quality module is hidden
    m = erp.call("GET", "/api/method/frappe.desk.form.load.getdoctype", params={"doctype": "Item"})
    order = [x["fieldname"] for x in next(d for d in m["docs"] if d["name"] == "Item")["fields"]]
    f, anchor = "default_manufacturer_part_no", "default_item_manufacturer"
    if order.index(f) != order.index(anchor) + 1:
        name = "Item-main-field_order"
        old = erp.doc("Property Setter", name).get("data", {}).get("value")
        if old:
            ss.manifest_restore("Property Setter", name, "value", old)
        order.remove(f)
        order.insert(order.index(anchor) + 1, f)
        ss.ensure_property("Item", "", "field_order", json.dumps(order))


MFR_PTYPES = ("read", "write", "create", "delete", "report", "export", "print", "email", "share", "import")
MFR_RIGHTS = {  # role: the permission types that are ON (every other one is written as 0: ERPNext treats a missing one as ON). The lead's ruling 2026-12-03.
    "Purchase User": ("read", "write", "create", "report", "print", "email"), "Purchase Manager": ("read", "write", "create", "report", "print", "email"),
    "Stock Manager": ("read", "write", "create", "delete", "report", "print", "email"),
    "System Manager": ("read", "write", "create", "delete", "report", "print", "email", "export", "share"),
    "Stock User": ("read", "report", "print", "email"), "Accounts User": ("read", "report", "print", "email"), "Accounts Manager": ("read", "report", "print", "email")}


def setup_manufacturer_access():
    """The Manufacturer stays a dropdown everywhere and the shop can add manufacturers: (1) quick entry on, so 'Create a new Manufacturer' in any dropdown
    opens a short pop-up (Short Name required, Full Name); (2) permissions written explicitly (Custom DocPerm via the Permission Manager; undo = reset):
    purchasing roles add and edit, only Stock Manager and System Manager delete, Stock and Accounts roles read."""
    ss.ensure_property("Manufacturer", "", "quick_entry", 1, "Check")
    ss.ensure_property("Manufacturer", "full_name", "allow_in_quick_entry", 1, "Check")
    have = ss._perms("Manufacturer")
    for role, on in MFR_RIGHTS.items():
        if (role, 0) not in have:
            ss._perm("add", parent="Manufacturer", role=role, permlevel=0)
        for ptype in MFR_PTYPES:
            ss._perm("update", doctype="Manufacturer", role=role, permlevel=0, ptype=ptype, value=1 if ptype in on else 0)
        have = ss._perms("Manufacturer")
    m = ss._load()
    m.setdefault("reset_perms", [])
    if "Manufacturer" not in m["reset_perms"]:
        m["reset_perms"].append("Manufacturer")
        ss._save(m)


def apply(brand_path=BRAND):
    erp.login()
    b = json.load(open(brand_path))
    url = ensure_logo(b["logo"])
    _set("System Settings", {"app_name": b["name"]})
    # splash_image: the picture shown while the login page and the desk load (ERPNext's hooks.py sets a blue "E" for it; this Website Settings field wins when set)
    _set("Website Settings", {"app_name": b["name"], "app_logo": url, "favicon": url, "title_prefix": b["name"], "splash_image": url})
    nav = erp.doc("Navbar Settings", "Navbar Settings")["data"]
    ss.manifest_restore("Navbar Settings", "Navbar Settings", "app_logo", nav.get("app_logo"))
    ss.manifest_restore("Navbar Settings", "Navbar Settings", "help_dropdown", nav.get("help_dropdown", []))
    rows = [{**r, "hidden": 1} for r in nav.get("help_dropdown", [])]
    r = erp.update("Navbar Settings", "Navbar Settings", {"app_logo": url, "help_dropdown": rows})
    assert "_error" not in r, r
    record_generated_icons()
    hide_home_onboarding_card()
    hide_flow_from_navigation()
    hide_manufacturing_module()
    add_manufacturer_links()
    hide_item_manufacturing_tab()
    hide_integrations_sidebar()
    setup_manufacturer_access()
    return url


if __name__ == "__main__":
    print("branding applied:", apply())
