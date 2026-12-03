"""Removes every record listed in purchasing_manifest.json, newest first. Does not touch anything else."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp, urllib.parse

MANIFEST = os.environ.get("PURCHASING_MANIFEST", os.path.join(os.path.dirname(os.path.abspath(__file__)), "purchasing_manifest.json"))

if __name__ == "__main__":
    erp.login()
    with open(MANIFEST) as f:
        m = json.load(f)
    for dt, name in reversed(m["created"]):
        r = erp.call("DELETE", f"/api/resource/{urllib.parse.quote(dt)}/{urllib.parse.quote(name)}")
        print(dt, name, "removed" if "_error" not in r else r)
    for dt in m.get("reset_perms", []):
        r = erp.call("POST", "/api/method/frappe.core.page.permission_manager.permission_manager.reset", {"doctype": dt})
        print("permissions reset to standard:", dt, "" if "_error" not in r else r)
    for dt, name, field, old in m.get("restore", []):
        r = erp.update(dt, name, {field: old})
        print("restored", dt, name, field, "->", old, "" if "_error" not in r else r)
    with open(MANIFEST, "w") as f:
        json.dump({"created": []}, f)
