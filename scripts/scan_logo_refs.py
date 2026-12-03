"""Read-only scan: where do the served pages still mention ERPNext's or Frappe's own logo files?
Fetches the login page and a few other public pages, the desk and a few module pages (as Administrator), and every script and stylesheet they load,
then lists each reference to *erpnext*logo* / *frappe*logo* / *frappe-framework* images with a few characters of context.
Changes nothing. Usage: python3 -I scripts/scan_logo_refs.py"""
import os, re, sys, urllib.request
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp

PUBLIC = ["/login", "/login?redirect-to=%2Fdesk", "/update-password", "/nonexistent-page-for-scan"]
PRIVATE = ["/desk", "/desk/selling", "/desk/stock", "/desk/accounting", "/desk/erpnext-settings", "/desk/point-of-sale"]
PATTERN = re.compile(r"[\w./-]*(?:erpnext|frappe)[\w.-]*(?:logo|framework)[\w.-]*\.(?:svg|png|ico|jpg)", re.I)


def get(path, logged_in):
    url = path if path.startswith("http") else erp.BASE + path
    try:
        if logged_in:
            return erp.op.open(urllib.request.Request(url), timeout=30).read().decode("utf-8", "replace")
        return urllib.request.urlopen(url, timeout=30).read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e:  # a 404 page still renders the site's own template: scan it too
        return e.read().decode("utf-8", "replace")


def hits(text):
    out = []
    for m in PATTERN.finditer(text):
        out.append((m.group(0), text[max(0, m.start() - 60): m.end() + 30].replace("\n", " ")))
    return out


def main():
    erp.login()
    seen_assets, report = set(), []
    pages = [(p, False) for p in PUBLIC] + [(p, True) for p in PRIVATE]
    for path, auth in pages:
        html = get(path, auth)
        for ref, ctx in hits(html):
            report.append((f"page {path}", ref, ctx))
        for a in re.findall(r'(?:src|href)="(/assets/[^"]+\.(?:js|css)[^"]*)"', html):
            if a in seen_assets:
                continue
            seen_assets.add(a)
            for ref, ctx in hits(get(a, auth)):
                report.append((f"asset {a.split('?')[0]}", ref, ctx))
    print(f"scanned {len(pages)} pages and {len(seen_assets)} scripts/stylesheets")
    if not report:
        print("no reference to an ERPNext/Frappe logo file found")
    for where, ref, ctx in report:
        print(f"- {where}: {ref}\n    ...{ctx}...")
    return report


if __name__ == "__main__":
    main()
