"""The CMS demo scripts run only against the two intended targets. python3 scripts/test_cms_target.py
Each script runs with the network blocked: "REFUSED" means it stopped before any request, "NETWORK" means the guard let it through."""
import os, subprocess, sys, tempfile
HERE = os.path.dirname(os.path.abspath(__file__))
LIVE_SITE = "cms.erp.zunkireelabs.com"
LIVE = {"ERP_BASE": "http://frontend:8080", "ERP_HOST": LIVE_SITE, "SITE": LIVE_SITE, "TENANT_COMPANY": "CMS Construction",
        "TENANT_ABBR": "CMSC", "TENANT_PREFIX": "", "TENANT_DEMO": "0", "SHOP_ADDRESS": "-"}
MAC = {"ERP_BASE": "http://127.0.0.1:8081", "SITE": "cms", "TENANT_COMPANY": "CMS Construction"}
TMP = tempfile.mkdtemp()
EXTRA = {"ERP_ADMIN_PASSWORD": "not-a-password", "SELLING_MANIFEST": TMP + "/s.json", "PURCHASING_MANIFEST": TMP + "/p.json", "FY_MANIFEST": TMP + "/f.json"}
BLOCK = """import os, runpy, socket, sys
def no(*a, **k): raise SystemExit("NETWORK")
socket.socket.connect = socket.create_connection = socket.getaddrinfo = no
sys.argv = sys.argv[1:]
sys.path.insert(0, os.path.dirname(sys.argv[0]))
runpy.run_path(sys.argv[0], run_name="__main__")"""


def run(script, env, *args):
    r = subprocess.run([sys.executable, "-c", BLOCK, os.path.join(HERE, script), *args],
                       env={"PATH": os.environ["PATH"], "HOME": TMP, **env}, capture_output=True, text=True, timeout=60)
    out = r.stdout + r.stderr
    return "REFUSED" if "REFUSED" in out else "NETWORK" if "NETWORK" in out else "other: " + out[-200:]


live, mac = {**LIVE, **EXTRA}, {**MAC, **EXTRA}
bad = {"nothing set": {}, "Mac mode on the pharmacy port": {**mac, "ERP_BASE": "http://127.0.0.1:8080"},
       "Mac mode with a site name header": {**mac, "ERP_HOST": "nexa.erp.zunkireelabs.com"},
       "Mac mode pointed at another host": {**mac, "ERP_BASE": "http://nexa.erp.zunkireelabs.com:8081"},
       "Mac mode on site frontend": {**mac, "SITE": "frontend"}, "live without a password": {k: v for k, v in live.items() if k != "ERP_ADMIN_PASSWORD"}}
for host in ("frontend", "nexa.erp.zunkireelabs.com", "pharma-inventory.zunkireelabs.com"):
    bad[f"live with ERP_HOST={host}"] = {**live, "ERP_HOST": host}
    bad[f"live with SITE={host}"] = {**live, "SITE": host}
for key in LIVE:
    bad[f"live without {key}"] = {k: v for k, v in live.items() if k != key}
    bad[f"live with wrong {key}"] = {**live, key: "x"}

failed = []
def check(label, got, want):
    print("PASS" if got == want else "FAIL", label, "" if got == want else got)
    if got != want:
        failed.append(label)

for label, env in bad.items():
    check(f"setup_cms refuses: {label}", run("setup_cms.py", env), "REFUSED")
    check(f"verify_cms refuses: {label}", run("verify_cms.py", env), "REFUSED")
for script in ("setup_cms.py", "verify_cms.py", "setup_company.py", "setup_fiscal_years.py"):
    check(f"{script} runs in Mac mode", run(script, mac), "NETWORK")
    check(f"{script} runs in live mode", run(script, live), "NETWORK")
# the shared scripts also build other businesses: they refuse only when "cms" is involved and the target is not exact
for script in ("setup_company.py", "setup_fiscal_years.py"):
    for label, env in (("CMS company on Nexa", {**live, "ERP_HOST": "nexa.erp.zunkireelabs.com", "SITE": "nexa.erp.zunkireelabs.com"}),
                       ("CMS company on the default site", {"TENANT_COMPANY": "CMS Construction", **EXTRA}),
                       ("live cms site without a company name", {k: v for k, v in live.items() if k != "TENANT_COMPANY"})):
        check(f"{script} refuses: {label}", run(script, env), "REFUSED")
    check(f"{script} still runs for another business", run(script, {"ERP_HOST": "nexa.erp.zunkireelabs.com", "TENANT_COMPANY": "Nexa Pharmacy", **EXTRA}), "NETWORK")
for key in ("SELLING_MANIFEST", "PURCHASING_MANIFEST"):
    check(f"setup_cms refuses without {key}", run("setup_cms.py", {k: v for k, v in live.items() if k != key}), "REFUSED")
for flag in ("--save-pharmacy", "--pharmacy-only"):
    check(f"verify_cms {flag} refuses in live mode", run("verify_cms.py", live, flag), "REFUSED")

# the old "Change" Website Script is made on the Mac only
STUB = """import sys; sys.path.insert(0, %r)
import setup_cms as s, erp, setup_purchasing as sp
made = []
erp.login = s.item_names_in_tables = s.show_project = s.records = sp.setup_bs_fields = lambda *a: None
s.branding = s.letter_head = lambda *a: None
s.change_business_link = lambda: made.append("box")
s.main(); print("BOX" if made else "NOBOX")""" % HERE
for label, env, want in (("live mode skips the Change box", live, "NOBOX"), ("Mac mode keeps the Change box", mac, "BOX")):
    r = subprocess.run([sys.executable, "-c", STUB], env={"PATH": os.environ["PATH"], "HOME": TMP, **env}, capture_output=True, text=True)
    check(label, (r.stdout.split() or [r.stderr[-200:]])[-1], want)

# live: the site starts empty. records() is NOT stubbed here; every create and submit is recorded by a fake site
EMPTY = """import sys, json; sys.path.insert(0, %r)
import setup_cms as s, erp, setup_purchasing as sp
made = []
erp.login = s.item_names_in_tables = sp.setup_bs_fields = lambda *a: None
s.branding = lambda *a: "/files/logo.png"
erp.doc = erp.get = lambda *a, **k: {"data": []}
erp.create = lambda dt, body: made.append(dt) or {"data": {"name": "x"}}
erp.submit = lambda dt, name: made.append("submit " + dt) or {}
erp.update = lambda *a: {"data": {}}
erp.call = lambda *a, **k: {"message": {}}
try:
    s.main()
finally:
    print(json.dumps(sorted(set(made))))""" % HERE
r = subprocess.run([sys.executable, "-c", EMPTY], env={"PATH": os.environ["PATH"], "HOME": TMP, **live}, capture_output=True, text=True)
check("live mode creates no master or transaction record (only the Letter Head)", (r.stdout.strip().splitlines() or [r.stderr[-200:]])[-1], '["Letter Head"]')
r = subprocess.run([sys.executable, "-c", STUB.replace('lambda: made.append("box")', "lambda: None").replace("s.records = ", "").replace(
    "s.main()", 's.records = lambda: made.append("records")\ns.main()')], env={"PATH": os.environ["PATH"], "HOME": TMP, **mac}, capture_output=True, text=True)
check("Mac mode still creates the demo records", (r.stdout.split() or [r.stderr[-200:]])[-1], "BOX")

# Project and Cost Center are shown on the buying, selling and stock screens, with their own undo that touches nothing else
SHOW = """import sys, json, os; sys.path.insert(0, %r)
import setup_cms as s, erp
tail = "-accounting_dimensions_section-hidden"
site = {dt + tail: "1" for dt in s.PROJECT_FORMS + ("Payment Entry",)}
site["Stock Entry" + tail] = "0"  # already shown before the run: undo must leave it shown
before, written = dict(site), []
erp.login = lambda: None
erp.doc = lambda dt, n: {"data": {"value": site[n]}} if n in site else {"_error": 404}
def update(dt, n, body): written.append((dt, n)); site[n] = body["value"]; return {"data": {}}
erp.update = update
s.manifests(); shared = open(sys.argv[1]).read()
s.show_project(); s.show_project()
shown = len(s.PROJECT_FORMS) == 12 and all(site[dt + tail] == "0" for dt in s.PROJECT_FORMS) and site["Payment Entry" + tail] == "1"
sys.argv = ["setup_cms.py", "--undo-project"]; s.main(); s.main()
ok = shown and site == before and len(written) == 22 and {d for d, n in written} == {"Property Setter"} and open(os.environ["PURCHASING_MANIFEST"]).read() == shared
print("OK" if ok else (shown, site, len(written)))""" % HERE
show = {**live, "SELLING_MANIFEST": TMP + "/show-s.json", "PURCHASING_MANIFEST": TMP + "/show-p.json"}
r = subprocess.run([sys.executable, "-c", SHOW, show["PURCHASING_MANIFEST"]], env={"PATH": os.environ["PATH"], "HOME": TMP, **show}, capture_output=True, text=True)
check("Project shown on 12 screens; --undo-project puts back only what it changed", (r.stdout.strip().splitlines() or [r.stderr[-200:]])[-1], "OK")
for label, env in (("nothing set", {}), ("live with ERP_HOST=nexa", {**live, "ERP_HOST": "nexa.erp.zunkireelabs.com"})):
    check(f"setup_cms --undo-project refuses: {label}", run("setup_cms.py", env, "--undo-project"), "REFUSED")

# the live checks notice any record on the empty site
COUNT = """import sys; sys.path.insert(0, %r)
import verify_cms as v
have = sys.argv[1]
v.rows = lambda dt, *f, **k: [{"name": "x"}] if dt == have else []
v.empty_checks(); print("BAD" if v.failed else "EMPTY")""" % HERE
for have, want in (("", "EMPTY"), ("Customer", "BAD"), ("Item", "BAD"), ("Sales Invoice", "BAD"), ("Payment Entry", "BAD"), ("Address", "BAD")):
    r = subprocess.run([sys.executable, "-c", COUNT, have], env={"PATH": os.environ["PATH"], "HOME": TMP, **live}, capture_output=True, text=True)
    check(f"live checks with {have or 'no records'}", (r.stdout.split() or [r.stderr[-200:]])[-1], want)

# the configuration inventory: same two targets, only reads, no secrets, stable order
for label, env in bad.items():
    if label in ("nothing set", "live with ERP_HOST=nexa.erp.zunkireelabs.com", "Mac mode on the pharmacy port"):
        check(f"cms_inventory refuses: {label}", run("cms_inventory.py", env), "REFUSED")
for label, env in (("Mac", mac), ("live", live)):
    check(f"cms_inventory runs in {label} mode", run("cms_inventory.py", env), "NETWORK")
INV = """import sys, json; sys.path.insert(0, %r)
import cms_inventory as inv, erp
def no(*a, **k): raise SystemExit("WRITE")
erp.create = erp.update = erp.submit = no
def call(method, path, *a, **k):
    if method != "GET": no()
    return {"data": []}
erp.call = call
docs = {"b": {"name": "b", "modified": "x", "api_secret": "s3", "value": 1, "rows": [{"name": "h2", "role": "Z"}, {"name": "h1", "role": "A"}]}, "a": {"name": "a", "value": 2}}
erp.get = lambda dt, **k: {"data": [{"name": n} for n in ("b", "a")]}
erp.doc = lambda dt, n: {"data": docs[n]}
print(json.dumps(inv.records("Role")))""" % HERE
r = subprocess.run([sys.executable, "-c", INV], env={"PATH": os.environ["PATH"], "HOME": TMP, **mac}, capture_output=True, text=True)
check("cms_inventory lines are sorted, without dates, child ids or secrets", (r.stdout.strip().splitlines() or [r.stderr[-200:]])[-1],
      '["Role | a | value = 2", "Role | b | rows[0].role = \\"Z\\"", "Role | b | rows[1].role = \\"A\\"", "Role | b | value = 1"]')

print(f"{len(failed)} FAILED" if failed else "cms target ok")
sys.exit(1 if failed else 0)
