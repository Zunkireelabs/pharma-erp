"""Removes the SAVED personal column lists ("Configure Columns") of the four item tables, for every user, so everybody sees the shop's columns again
(Product Name, Generic Name, ...). A saved list overrides the shop list and hides new columns. Only the GridView entry of Purchase Order Item, Purchase Receipt Item,
Purchase Invoice Item and Sales Invoice Item is removed from the parent document type's saved settings (table __UserSettings); every other saved setting stays.
  python3 -I scripts/reset_row_columns.py            dry run: lists what would be removed (the default)
  python3 -I scripts/reset_row_columns.py --apply    writes MANIFEST first (the old saved text of every row it changes), then removes the entries
  python3 -I scripts/reset_row_columns.py --undo     puts the old saved text back from MANIFEST
Env: CONTAINER (default pharma-erp-backend-1), SITE (frontend), MANIFEST (default scripts/column_reset_manifest.json, not in git; on a server keep it outside the clone).
Runs the database part inside the container through docker exec (docker CLI needed, plain python3 on the host, standard library only)."""
import json, os, subprocess, sys

CONTAINER = os.environ.get("CONTAINER", "pharma-erp-backend-1")
SITE = os.environ.get("SITE", "frontend")
MANIFEST = os.environ.get("MANIFEST", os.path.join(os.path.dirname(os.path.abspath(__file__)), "column_reset_manifest.json"))
ROWS = {"Purchase Order Item": "Purchase Order", "Purchase Receipt Item": "Purchase Receipt", "Purchase Invoice Item": "Purchase Invoice", "Sales Invoice Item": "Sales Invoice"}


def in_container(code):
    r = subprocess.run(["docker", "exec", "-i", CONTAINER, "bash", "-c", "cd /home/frappe/frappe-bench/sites && ../env/bin/python -W ignore -"], input=code, capture_output=True, text=True)
    if r.returncode:
        sys.exit("database step failed: " + r.stderr[-400:])
    return json.loads(r.stdout.strip().splitlines()[-1])


def find():
    """Every saved settings row of the four parent document types that holds a GridView entry for one of the item tables: [{user, doctype, old (the saved text), removes}]."""
    code = ("import json, frappe\nfrappe.init(site=%r); frappe.connect()\nROWS = %r\nout = []\n"
            "for user, dt, data in frappe.db.sql('select user, doctype, data from __UserSettings where doctype in %%s', (tuple(ROWS.values()),)):\n"
            "    try:\n        d = json.loads(data or '{}')\n    except ValueError:\n        continue\n"
            "    gv = d.get('GridView') or {}\n    hit = [k for k in ROWS if k in gv and ROWS[k] == dt]\n"
            "    if hit:\n        out.append({'user': user, 'doctype': dt, 'old': data, 'removes': hit})\n"
            "total = frappe.db.sql('select count(*) from __UserSettings')[0][0]\nprint(json.dumps({'rows': out, 'total': total}))\n") % (SITE, ROWS)
    return in_container(code)


def write(pairs):
    """pairs: [(user, doctype, new_text)] written to __UserSettings, then the settings cache of those users is cleared."""
    code = ("import json, frappe\nfrappe.init(site=%r); frappe.connect()\nfor user, dt, text in json.loads(%r):\n"
            "    frappe.db.sql('update __UserSettings set data=%%s where user=%%s and doctype=%%s', (text, user, dt))\n"
            "    frappe.cache.hdel('_user_settings', dt + '::' + user)\nfrappe.db.commit()\nfrappe.clear_cache()\nprint(json.dumps(len(json.loads(%r))))\n") % (SITE, json.dumps(pairs), json.dumps(pairs))
    return in_container(code)


def stripped(old, removes):
    d = json.loads(old)
    for k in removes:
        d["GridView"].pop(k, None)
    if not d["GridView"]:
        d["GridView"] = None  # the same empty value ERPNext itself leaves
    return json.dumps(d)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "--dry-run"
    if mode == "--undo":
        m = json.load(open(MANIFEST))
        n = write([(r["user"], r["doctype"], r["old"]) for r in m["rows"]])
        print(f"restored {n} saved settings rows from {MANIFEST}")
        return
    found = find()
    rows = found["rows"]
    users = sorted({r["user"] for r in rows})
    for r in rows:
        print(f"  {r['user']:34} {r['doctype']:18} removes the saved columns of: {', '.join(r['removes'])}")
    print(f"{len(rows)} saved column lists in {len(users)} user(s) ({found['total']} saved settings rows in all; only the GridView entry of the four item tables is removed)")
    if mode != "--apply":
        print("dry run: nothing written")
        return
    if rows:
        json.dump({"rows": [{"user": r["user"], "doctype": r["doctype"], "old": r["old"]} for r in rows]}, open(MANIFEST, "w"), indent=1)  # the old text is on disk BEFORE the change
        write([(r["user"], r["doctype"], stripped(r["old"], r["removes"])) for r in rows])
    after = find()
    print(f"after: {len(after['rows'])} saved column lists left; {after['total']} saved settings rows in all")


if __name__ == "__main__":
    main()
