"""Create the company on a NEW EMPTY site (the step before setup_selling.py). Names come from tenant.py (TENANT_COMPANY, TENANT_ABBR, TENANT_PREFIX).
Runs ERPNext's own setup wizard (Nepal, NPR, VAT 13% template, chart of accounts, units, groups), then adds what the setup scripts assume:
Bank account, POS Profile "<prefix>Counter-1", and the shop Address. No dummy data. Real shop details (SHOP_ADDRESS) only from the untracked .env.
Re-runnable: does nothing for what already exists.   python3 -I scripts/setup_company.py   (ERP_BASE / ERP_HOST point it at the site)"""
import datetime, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp
import tenant as T
from cms_target import guard_if_cms


# Nepal fiscal years (Shrawan 1 to Ashadh end), confirmed by the owner on 2026-12-18. Their length changes from year to year (the 2084/85 year has 365 days minus one),
# so there is no rule to compute: this table is the one place; add the next year here and in a test when the owner confirms it.
FISCAL_YEARS = {"2026-2027": ("2026-07-17", "2027-07-16"), "2027-2028": ("2027-07-17", "2028-07-15"), "2028-2029": ("2028-07-16", "2029-07-15")}


def fy(today: datetime.date):
    """(start, end) of the Nepal fiscal year that holds `today`; ValueError when it is outside the confirmed years."""
    for start, end in FISCAL_YEARS.values():
        if start <= today.isoformat() <= end:
            return start, end
    raise ValueError(f"{today} is outside the confirmed fiscal years {list(FISCAL_YEARS)}: add the next year to FISCAL_YEARS in setup_company.py")


def company_exists() -> bool:
    return bool(erp.doc("Company", T.COMPANY).get("data"))


def run_wizard() -> None:
    start, end = fy(datetime.date.today())
    # no "email": the wizard then creates no extra user (Administrator stays the only one)
    args = {"language": "en", "country": "Nepal", "timezone": "Asia/Kathmandu", "currency": "NPR", "company_name": T.COMPANY,
            "company_abbr": T.ABBR, "chart_of_accounts": "Standard", "fy_start_date": start, "fy_end_date": end}
    r = erp.call("POST", "/api/method/frappe.desk.page.setup_wizard.setup_wizard.setup_complete", {"args": args})
    # the wizard can outlast one request; wait for the company instead of trusting the reply
    for _ in range(60):
        if company_exists():
            return
        time.sleep(5)
    raise SystemExit(f"setup wizard did not create {T.COMPANY}: {r}")


def ensure(doctype: str, name: str, body: dict) -> None:
    if not erp.doc(doctype, name).get("data"):
        r = erp.create(doctype, {**body, "name": name})
        assert "_error" not in r, r


def main() -> None:
    guard_if_cms()
    erp.login()
    if not company_exists():
        run_wizard()
    c = erp.doc("Company", T.COMPANY)["data"]
    ensure("Account", f"{T.PREFIX}Bank - {T.ABBR}", {"account_name": T.PREFIX + "Bank", "company": T.COMPANY,
           "parent_account": f"Bank Accounts - {T.ABBR}", "account_type": "Bank", "is_group": 0})
    adr = None
    parts = [x.strip() for x in (erp.setting("SHOP_ADDRESS") or "").split(",") if x.strip()]
    if len(parts) >= 2:  # "Line one, Line two, City"; unset = no address, the bill prints without one
        adr = f"{T.COMPANY}-Billing"
        ensure("Address", adr, {"address_title": T.COMPANY, "address_type": "Billing", "address_line1": parts[0],
               "address_line2": ", ".join(parts[1:-1]), "city": parts[-1], "country": "Nepal",
               "links": [{"link_doctype": "Company", "link_name": T.COMPANY}]})
    ensure("POS Profile", f"{T.PREFIX}Counter-1", {"company": T.COMPANY, "warehouse": f"Stores - {T.ABBR}", "currency": "NPR",
           "selling_price_list": "Standard Selling", "taxes_and_charges": f"Nepal Tax - {T.ABBR}", "write_off_account": c.get("write_off_account"),
           "write_off_cost_center": c.get("cost_center"), "company_address": adr,
           "payments": [{"mode_of_payment": "Cash", "default": 1}], "applicable_for_users": [{"user": "Administrator", "default": 1}]})
    print(f"company {T.COMPANY} ({T.ABBR}) ready")


if __name__ == "__main__":
    if "--check" in sys.argv:
        assert fy(datetime.date(2026, 12, 13)) == ("2026-07-17", "2027-07-16")
        assert fy(datetime.date(2027, 7, 16)) == ("2026-07-17", "2027-07-16")
        assert fy(datetime.date(2027, 7, 17)) == ("2027-07-17", "2028-07-15")
        print("fy ok")
    else:
        main()
