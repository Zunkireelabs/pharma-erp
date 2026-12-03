"""Opens the main screens in a browser (agent-browser, then closes it) and reports any ERPNext onboarding card, tutorial video, iframe, ERPNext logo image,
"Watch video"/"Learn more"/"Frappe School" text. Used by verify_selling.py when BROWSER_SCAN=1.   python3 -I scripts/scan_screens.py"""
import json, os, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp

BASE = "http://127.0.0.1:8080/"
SESSION = "screen-scan"
ROUTES = ["desk/home", "desk/accounting", "desk/invoicing", "desk/payments", "desk/financial-reports", "desk/selling", "desk/buying", "desk/stock", "desk/assets",
          "desk/manufacturing", "desk/projects", "desk/quality", "desk/crm", "desk/support", "desk/erpnext-settings", "desk/selling/point-of-sale", "desk/customer",
          "desk/sales-invoice", "desk/item", "desk/purchase-receipt"]
BAD = r"/steps done|Implementation Guide|Get your books|Make your first sale|Get to know|youtube|Watch video|Learn more|Frappe School|Dismiss/i"


def ab(*args):
    return subprocess.run(["agent-browser", "--session", SESSION, *args], capture_output=True, text=True, timeout=120).stdout


def scan(user="Administrator", pwd=None):
    pwd = pwd or erp.admin_password()
    ab("open", BASE + "login")
    snap = ab("snapshot", "-i")
    ref = lambda label: next(l.split("ref=e")[1].split("]")[0] for l in snap.splitlines() if label in l)
    ab("fill", "@e" + ref('textbox "Email"'), user); ab("fill", "@e" + ref('textbox "Password"'), pwd); ab("click", "@e" + ref('button "Continue"'))
    import time; time.sleep(6)
    results = {}
    try:
        for r in ROUTES:
            ab("open", BASE + r); time.sleep(5)
            js = ("(()=>{const t=document.body.innerText;return JSON.stringify({notfound:/not found/i.test(t.slice(0,300)),hits:(t.match(" + BAD + "g)||[]),"
                  "media:document.querySelectorAll('iframe, video, img[src*=\"video-placeholder\"], img[src*=\"erpnext-logo\"]').length})})()")
            out = ab("eval", js).strip().strip('"').replace('\\"', '"')
            try:
                results[r] = json.loads(out.splitlines()[-1].strip('"').replace('\\"', '"'))
            except Exception:
                results[r] = {"error": out[-100:]}
    finally:
        ab("close")
    return results


if __name__ == "__main__":
    res = scan()
    bad = {k: v for k, v in res.items() if v.get("hits") or v.get("media") or v.get("notfound") or v.get("error")}
    print(json.dumps({"screens": len(res), "problems": bad}, indent=1))
    sys.exit(1 if bad else 0)
