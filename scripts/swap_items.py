"""One-time swap of the local TEST items to the new naming (Piece A2). Dry run by default.
  python3 -I scripts/swap_items.py            list what would change (dry run)
  python3 -I scripts/swap_items.py --apply    write scripts/item_swap_manifest.json FIRST (every old value), then change the items
  python3 -I scripts/swap_items.py --undo     put every old value back from the manifest
Rule: an item whose code starts "TEST-": Product Name = the code text, Generic Name = the old item_name (only when the group is Medicine; the new rule blanks it
for any other group), maker = its own, or TEST-Maker when it has none. Any other item in Medicine with no maker gets TEST-Maker. Codes never change.
The values are written straight to the database (no document hooks): the hooks would blank the generic names of non-Medicine items and an undo could not restore them."""
import json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp

# Local defaults; on another site set CONTAINER, SITE and MANIFEST (a path OUTSIDE the repo clone, e.g. /root/tenant/<site>/manifests/item_swap.json) and ERP_BASE / ERP_HOST for erp.py.
# Needs the docker CLI on the machine that runs it (plain python3, standard library only).
MANIFEST = os.environ.get("MANIFEST", os.path.join(os.path.dirname(os.path.abspath(__file__)), "item_swap_manifest.json"))
CONTAINER = os.environ.get("CONTAINER", "pharma-erp-backend-1")
SITE = os.environ.get("SITE", "frontend")
FIELDS = ("item_name", "custom_generic_name", "default_item_manufacturer")
MAKER = "TEST-Maker"


def plan():
    its = erp.get("Item", fields=["name", "item_group", *FIELDS], limit_page_length=1000)["data"]
    n = erp.call("GET", "/api/method/frappe.client.get_count", params={"doctype": "Item"})["message"]
    assert len(its) == n, ("counted items != tabItem count", len(its), n)
    out = []
    for i in its:
        old = {f: i[f] for f in FIELDS}
        new = dict(old)
        if i["name"].startswith("TEST-"):
            if i["item_name"] != i["name"]:  # already swapped (Product Name = code text): leave name and generic alone, so a second run changes nothing
                new["item_name"] = i["name"]
                new["custom_generic_name"] = i["item_name"] if i["item_group"] == "Medicine" else None
            new["default_item_manufacturer"] = i["default_item_manufacturer"] or MAKER
        elif i["item_group"] == "Medicine" and not i["default_item_manufacturer"]:
            new["default_item_manufacturer"] = MAKER
        if new != old:
            out.append({"item": i["name"], "group": i["item_group"], "old": old, "new": new})
    return len(its), out


def write_db(changes):
    """changes: [(item, {field: value})]. Runs inside the container with frappe's own database layer; no hooks."""
    code = ("import json, frappe\nfrappe.init(site=%r); frappe.connect()\nfor n, v in json.loads(%r):\n"
            "    frappe.db.set_value('Item', n, v, update_modified=False)\nfrappe.db.commit()\nprint('written', len(json.loads(%r)))\n") % (SITE, json.dumps(changes), json.dumps(changes))
    r = subprocess.run(["docker", "exec", "-i", CONTAINER, "bash", "-c", "cd /home/frappe/frappe-bench/sites && ../env/bin/python -"], input=code, capture_output=True, text=True)
    if r.returncode:
        sys.exit("database write failed: " + r.stderr[-400:])
    print(r.stdout.strip().splitlines()[-1])


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--dry-run"
    erp.login()
    state = json.load(open(MANIFEST)).get("status") if os.path.exists(MANIFEST) else None
    if mode == "--undo":
        m = json.load(open(MANIFEST))
        assert m["status"] == "applied", "nothing to undo"
        write_db([(x["item"], x["old"]) for x in m["items"]])
        if m["maker_created"]:
            r = erp.call("DELETE", "/api/resource/Manufacturer/" + MAKER)
            assert "_error" not in r, r
        m["status"] = "undone"
        json.dump(m, open(MANIFEST, "w"), indent=1)
        return
    total, ch = plan()
    print(f"{total} items counted, {len(ch)} change:")
    for c in ch:
        print(f"  {c['item']:34} {c['group']:22} name {c['old']['item_name']!r} -> {c['new']['item_name']!r} | generic {c['old']['custom_generic_name']!r} -> {c['new']['custom_generic_name']!r} | maker {c['old']['default_item_manufacturer']!r} -> {c['new']['default_item_manufacturer']!r}")
    if mode != "--apply":
        print("dry run: nothing written")
        return
    assert state != "applied", "already applied: --undo first"
    made = not erp.doc("Manufacturer", MAKER).get("data")
    # every old value goes into the manifest BEFORE anything is changed
    json.dump({"status": "applied", "maker_created": made, "items": ch}, open(MANIFEST, "w"), indent=1)
    if made:
        r = erp.create("Manufacturer", {"short_name": MAKER, "full_name": MAKER})
        assert "_error" not in r, r
    write_db([(c["item"], c["new"]) for c in ch])


if __name__ == "__main__":
    main()
