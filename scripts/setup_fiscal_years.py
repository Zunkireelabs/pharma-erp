"""Puts the owner's confirmed Nepal fiscal years (setup_company.FISCAL_YEARS) into the site: an existing record is corrected in place, a missing one is created.
Re-runnable: when everything is already right it does nothing. Every old value is written to the undo file BEFORE anything is changed.
  python3 -I scripts/setup_fiscal_years.py            apply
  python3 -I scripts/setup_fiscal_years.py --undo     put the old dates back and remove the years this script created
The undo file is FY_MANIFEST (default scripts/fiscal_year_manifest.json, not in git; on a server set it outside the clone).
ERPNext does not let a saved Fiscal Year change its start date, so an EXISTING record is corrected straight in the database through `docker exec` (CONTAINER, SITE; defaults = the
local test site); new records are created through the API. Needs the docker CLI on the machine that runs it, plain python3 (standard library only)."""
import datetime, json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp
from setup_company import FISCAL_YEARS
from cms_target import guard_if_cms

CONTAINER = os.environ.get("CONTAINER", "pharma-erp-backend-1")
SITE = os.environ.get("SITE", "frontend")
MANIFEST = os.environ.get("FY_MANIFEST", os.path.join(os.path.dirname(os.path.abspath(__file__)), "fiscal_year_manifest.json"))


def short(start, end):  # ERPNext wants the end exactly one year minus a day after the start unless the year is marked short
    s = datetime.date.fromisoformat(start)
    return int(datetime.date.fromisoformat(end) != s.replace(year=s.year + 1) - datetime.timedelta(days=1))


def write_db(name, values):
    code = ("import frappe\nfrappe.init(site=%r); frappe.connect()\nfrappe.db.set_value('Fiscal Year', %r, %r, update_modified=False)\nfrappe.db.commit()\nfrappe.clear_cache()\nprint('written')\n"
            % (SITE, name, values))
    r = subprocess.run(["docker", "exec", "-i", CONTAINER, "bash", "-c", "cd /home/frappe/frappe-bench/sites && ../env/bin/python -"], input=code, capture_output=True, text=True)
    if r.returncode:
        sys.exit("database write failed: " + r.stderr[-300:])


def load():
    return json.load(open(MANIFEST)) if os.path.exists(MANIFEST) else {"created": [], "changed": []}


def save(m):
    json.dump(m, open(MANIFEST, "w"), indent=1)


def apply():
    guard_if_cms()
    erp.login()
    m = load()
    for name, (start, end) in FISCAL_YEARS.items():
        d = (erp.doc("Fiscal Year", name).get("data") or {})
        if d and str(d["year_start_date"]) == start and str(d["year_end_date"]) == end and int(d.get("is_short_year") or 0) == short(start, end):
            print(name, "already right")
            continue
        body = {"year_start_date": start, "year_end_date": end, "is_short_year": short(start, end)}
        if d:
            m["changed"].append({"name": name, "old": {k: str(d[k]) if "date" in k else d[k] for k in ("year_start_date", "year_end_date", "is_short_year")}})
            save(m)  # the old values are on disk before the change
            write_db(name, body)
            r = {}
        else:
            m["created"].append(name)
            save(m)
            r = erp.create("Fiscal Year", {"year": name, **body})
        assert "_error" not in r, r
        print(name, "set to", start, end)


def undo():
    guard_if_cms()
    erp.login()
    m = load()
    for c in m["changed"]:
        write_db(c["name"], c["old"])
    for name in reversed(m["created"]):
        r = erp.call("DELETE", "/api/resource/Fiscal%20Year/" + name)
        assert "_error" not in r, r
    save({"created": [], "changed": []})
    print("fiscal years restored")


if __name__ == "__main__":
    undo() if "--undo" in sys.argv else apply()
