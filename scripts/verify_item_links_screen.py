"""On-screen check (agent-browser, local site only): in the item grid of a saved PO, Receipt, Purchase Invoice and Sales Invoice the Item cell shows the
product name only, never "CODE: name"; then a NEW unsaved Purchase Order: typing a name offers the item. Run: python3 -I scripts/verify_item_links_screen.py
agent-browser is found on PATH or under nvm. The Administrator password is read by erp.py from .env and never printed. The browser is closed at the end."""
import glob, json, os, shutil, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp

AB = shutil.which("agent-browser") or next(iter(sorted(glob.glob(os.path.expanduser("~/.nvm/versions/node/*/bin/agent-browser")))), None)
SES = "pharma-item-links"
DOCS = [("Purchase Order", "purchase-order", "PUR-ORD-2026-00001"), ("Purchase Receipt", "purchase-receipt", "MAT-PRE-2026-00001"),
        ("Purchase Invoice", "purchase-invoice", "ACC-PINV-2026-00001"), ("Sales Invoice", "sales-invoice", "ACC-SINV-2026-00001")]
RESULTS = []


def ab(*args):
    r = subprocess.run([AB, "--session", SES, *args], capture_output=True, text=True, timeout=90)
    return (r.stdout or "").strip().splitlines()[-1] if (r.stdout or "").strip() else ""


def js(code):
    out = ab("eval", code)
    try:
        return json.loads(json.loads(out)) if out.startswith('"') else json.loads(out)
    except Exception:
        return out


def check(name, ok, detail=""):
    RESULTS.append(ok)
    print(("PASS " if ok else "FAIL ") + name + (f"  [{detail}]" if detail else ""))


def login():
    ab("open", "http://127.0.0.1:8080/login")
    ab("wait", "--text", "Sign In")
    snap = subprocess.run([AB, "--session", SES, "snapshot", "-i"], capture_output=True, text=True).stdout
    if "Sign In" not in snap:
        return  # already logged in
    ref = lambda label: next(l.split("ref=")[1].split("]")[0] for l in snap.splitlines() if f'textbox "{label}"' in l)
    ab("fill", "@" + ref("Email"), "Administrator")
    ab("fill", "@" + ref("Password"), erp.admin_password())
    ab("press", "Enter")
    ab("wait", "--load", "networkidle")


def grid_cells(route, name):
    for _ in range(3):  # the first page after a login can come up before the grid is drawn: open it again
        ab("open", f"http://127.0.0.1:8080/desk/{route}/{name}")
        ab("wait", "--load", "networkidle")
        ab("wait", "3000")
        cells = js('JSON.stringify([...document.querySelectorAll("[data-fieldname=items] .grid-body .data-row [data-fieldname=item_code]")].map(c=>c.innerText.trim()))')
        if cells:
            break
    return cells


def main():
    if not AB:
        sys.exit("agent-browser not found")
    erp.login()
    try:
        login()
        for dt, route, name in DOCS:
            codes = [r["item_code"] for r in erp.doc(dt, name)["data"]["items"]]
            want = [erp.doc("Item", c)["data"]["item_name"] for c in codes]
            got = grid_cells(route, name)
            check(f"{dt} {name}: Item cell shows the product name only", isinstance(got, list) and got == want, f"cells={got} want={want}")
        ab("open", "http://127.0.0.1:8080/desk/purchase-order/new")
        ab("wait", "--load", "networkidle")
        ab("wait", "2000")
        # a new unsaved order: add a row, type part of a name in the Product Name cell, read the dropdown (the grey second line is reported, not judged)
        snap = lambda: subprocess.run([AB, "--session", SES, "snapshot", "-i"], capture_output=True, text=True).stdout
        ref = lambda text, key: next(l.split("ref=")[1].split("]")[0] for l in text.splitlines() if key in l)
        ab("click", "@" + ref(snap(), 'button "Add row"'))
        ab("wait", "1500")
        ab("fill", "@" + ref(snap(), 'combobox "Product Name"'), "Paracetamol 500")
        ab("wait", "3000")
        opts = [l.split('option "')[1].rsplit('"', 1)[0] for l in snap().splitlines() if 'option "' in l and "Paracetamol" in l]
        print("picker options:", opts)
        check("typing a name in a new draft offers the item", any("Paracetamol" in o for o in opts), str(opts)[:200])
        print("code still shown in grey in the dropdown:", any("TEST-" in o for o in opts))
    finally:
        ab("close")
    print(f"{sum(RESULTS)}/{len(RESULTS)} passed")
    sys.exit(0 if all(RESULTS) else 1)


if __name__ == "__main__":
    main()
