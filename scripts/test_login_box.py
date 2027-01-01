"""The "business name + Change" box on the sign-in page: only on a site with business_name and start_page_url. python3 scripts/test_login_box.py (needs node)."""
import json, os, subprocess, sys, types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP = os.path.join(ROOT, "branding_app", "zunkiree_pharma")
PKG = os.path.join(APP, "zunkiree_pharma")
failed = []


def check(label, ok, detail=""):
    print("PASS" if ok else "FAIL", label, "" if ok else detail)
    if not ok:
        failed.append(label)


frappe = types.ModuleType("frappe")
frappe.whitelist = lambda *a, **k: lambda f: f
frappe.utils = types.ModuleType("frappe.utils")
frappe.utils.cint = lambda v: int(v or 0)
sys.modules.update({"frappe": frappe, "frappe.utils": frappe.utils})
sys.path.insert(0, APP)
from zunkiree_pharma import api

START = "https://erp.zunkireelabs.com"


def head(conf, before=None):
    frappe.conf = conf
    out = api.website_context({"body_include": before})
    return None if out is None else out["body_include"]  # the sign-in page replaces the head block, so not head_include


got = head({"business_name": "cms", "start_page_url": START}, "<style></style>")
check("both keys: name and address are added, what was there stays", got == f'<style></style><div id="zk-business" data-name="cms" data-start="{START}" hidden></div>', got)
check("the Mac start page is allowed", head({"business_name": "cms", "start_page_url": "http://127.0.0.1:8090"}) is not None)
for label, conf in (("no keys", {}), ("name only", {"business_name": "cms"}), ("address only", {"start_page_url": START}),
                    *[(f"address {u}", {"business_name": "cms", "start_page_url": u}) for u in
                      ("javascript:alert(1)", "http://evil.com", "http://127.0.0.1.evil.com", "http://127.0.0.1@evil.com", "//evil.com")]):
    check(f"no box: {label}", head(conf) is None, head(conf))
got = head({"business_name": '"><script>x</script>', "start_page_url": START})
check("the name is escaped", "<script>" not in got and '"><' not in got, got)

hooks = open(os.path.join(PKG, "hooks.py"), encoding="utf-8").read()
check("hooks.py wires the context hook and the script", '"zunkiree_pharma.api.website_context"' in hooks and "js/login_box.js?v=1" in hooks)

# login_box.js in a bare fake page
PAGE = """
const [meta, form] = JSON.parse(process.argv[1]), added = [];
const el = () => ({ style: {}, setAttribute() {}, kids: [], append(...k) { this.kids.push(...k); } });
// as in the real page: the settings tag comes AFTER the script, so it exists only once the page has finished loading
let loaded = false, ready = () => {};
global.document = { readyState: "loading", addEventListener: (e, f) => { ready = f; }, createElement: el,
  querySelector: s => s === "#zk-business" ? (loaded && meta ? { dataset: meta } : null) : (form ? { prepend: b => added.push(b) } : null) };
require(process.argv[2]);
loaded = true; ready();
console.log(JSON.stringify(added.map(b => b.kids.map(k => [k.textContent, k.href || null]))));
"""
js = os.path.join(PKG, "public", "js", "login_box.js")
meta = {"name": "cms", "start": START}
for label, args, want in (("draws tick, name and Change", [meta, True], [[["\u2713", None], ["cms", None], ["Change", START]]]),
                          ("nothing without the settings", [None, True], []), ("nothing on a page without the sign-in form", [meta, False], [])):
    r = subprocess.run(["node", "-e", PAGE, json.dumps(args), js], capture_output=True, text=True)
    got = json.loads(r.stdout) if r.returncode == 0 else r.stderr[-200:]
    check(f"script: {label}", got == want, str(got))

print(f"{len(failed)} FAILED" if failed else "login box ok")
sys.exit(1 if failed else 0)
