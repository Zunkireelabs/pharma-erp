"""The "Flow" button stays off on every site except one whose site_config has zk_show_flow = 1. python3 scripts/test_flow_switch.py (needs node)."""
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

for value, want in ((None, False), (0, False), ("0", False), (1, True), ("1", True)):
    frappe.conf = {} if value is None else {"zk_show_flow": value}
    boot = {}
    api.extend_bootinfo(boot)
    got = boot["zunkiree_brand"].get("show_flow")
    check(f"boot data with zk_show_flow={value!r}", got is want, repr(got))

# brand.js in a bare fake page: is window.flow.toggle left alone, and is the page marked for the style sheet?
PAGE = """
const show = JSON.parse(process.argv[1]), classes = [];
const toggle = () => "open";
global.document = { documentElement: { classList: { add: c => classes.push(c) } }, querySelectorAll: () => [], addEventListener() {} };
global.frappe = { boot: { zunkiree_brand: { show_flow: show } } };
global.window = { frappe: global.frappe, flow: { toggle }, location: { pathname: "/desk/setup/home" } };
global.MutationObserver = class { observe() {} };
global.setInterval = () => 0; global.clearInterval = () => {};
require(process.argv[2]);
console.log(JSON.stringify({ kept: window.flow.toggle === toggle, marked: classes.includes("zk-flow") }));
"""
for show in (False, True):
    r = subprocess.run(["node", "-e", PAGE, json.dumps(show), os.path.join(PKG, "public", "js", "brand.js")], capture_output=True, text=True)
    got = json.loads(r.stdout) if r.returncode == 0 else r.stderr[-300:]
    check(f"page with show_flow={show}: panel and Ctrl+I {'work' if show else 'off'}", got == {"kept": show, "marked": show}, str(got))

css = open(os.path.join(PKG, "public", "css", "brand.css"), encoding="utf-8").read()
rule = [line for line in css.splitlines() if "sidebar-flow" in line and "{" in line]
parts = [s.strip() for s in rule[0].split("{")[0].split(",")] if len(rule) == 1 else []
check("style sheet hides the button only on pages not marked zk-flow", bool(parts) and all(p.startswith("html:not(.zk-flow) ") for p in parts), str(rule))

print(f"{len(failed)} FAILED" if failed else "flow switch ok")
sys.exit(1 if failed else 0)
