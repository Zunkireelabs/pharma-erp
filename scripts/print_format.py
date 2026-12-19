"""Loads the bill as Print Format 'Zunkiree Bill': scripts/print/bs_macros.html + scripts/print/sales_bill.html (one Jinja text, no Server Script).
It is made the default for Sales Invoice (Property Setter) and the POS print (POS Profile print_format). Company gets the DDA number field
and TEST placeholders for PAN / phone / DDA (the shop gives the real ones later). Re-runnable; old values go in selling_manifest.json."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import erp
import setup_selling as ss

HERE = os.path.dirname(os.path.abspath(__file__))
NAME = "Zunkiree Bill"


def bill_html():
    macros = open(os.path.join(HERE, "print", "bs_macros.html"), encoding="utf-8").read()
    bill = open(os.path.join(HERE, "print", "sales_bill.html"), encoding="utf-8").read()
    return macros + "\n" + bill


def _fill(doctype: str, name: str, field: str, desired) -> None:
    """Put `desired` in `field` only when the field is empty or still a TEST placeholder. A real value (typed by hand, or already filled from .env) is never
    overwritten, and a TEST placeholder never replaces a real value. The old value goes to the manifest first (undo puts it back)."""
    if not desired:
        return
    cur = erp.doc(doctype, name)["data"].get(field)
    if cur == desired or (cur not in (None, "") and not str(cur).startswith("TEST")):
        return
    ss.manifest_restore(doctype, name, field, cur)
    r = erp.update(doctype, name, {field: desired})
    assert "_error" not in r, r


def _shop_address(parts: list) -> dict:
    """'Line one, Line two, City' from SHOP_ADDRESS -> the three printed Address lines (first = line 1, last = city, anything between = line 2)."""
    parts = [x.strip() for x in parts if x.strip()]
    if len(parts) < 2:
        return {}
    return {"address_line1": parts[0], "address_line2": ", ".join(parts[1:-1]), "city": parts[-1]}


def setup_shop_details() -> None:
    """The real shop details printed on the bill come from the UNTRACKED .env (SHOP_NAME, SHOP_ADDRESS, SHOP_DDA, SHOP_PAN, SHOP_PHONE): never from a tracked file.
    Printed fields only: the Company is not renamed and no account changes. Without .env values the TEST placeholders are used for DDA, PAN and phone."""
    ss.ensure_custom_field("Company", "custom_dda_no", fieldtype="Data", label="DDA no.", insert_after="tax_id")
    ss.ensure_custom_field("Company", "custom_shop_name", fieldtype="Data", label="Shop name (printed on the bill)", insert_after="company_name")
    _fill("Company", ss.COMPANY, "custom_shop_name", erp.setting("SHOP_NAME"))
    _fill("Company", ss.COMPANY, "tax_id", erp.setting("SHOP_PAN") or ss.PAN)
    _fill("Company", ss.COMPANY, "phone_no", erp.setting("SHOP_PHONE") or ss.PHONE)
    _fill("Company", ss.COMPANY, "custom_dda_no", erp.setting("SHOP_DDA") or ss.DDA)
    new = _shop_address((erp.setting("SHOP_ADDRESS") or "").split(","))
    adr = erp.doc("POS Profile", ss.PROFILE)["data"].get("company_address")
    if new and adr:
        cur = erp.doc("Address", adr)["data"]
        if (cur.get("address_line1") or "").strip() in ("", "Buspark") or str(cur.get("address_line1")).startswith("TEST"):
            for f, val in new.items():
                if (cur.get(f) or "") != val:
                    ss.manifest_restore("Address", adr, f, cur.get(f))
            r = erp.update("Address", adr, new)
            assert "_error" not in r, r


def setup_bill() -> None:
    setup_shop_details()
    ss.ensure_doc("Print Format", NAME, {"doc_type": "Sales Invoice", "print_format_type": "Jinja", "custom_format": 1, "standard": "No",
                                         "disabled": 0, "html": bill_html()})
    ss.ensure_property("Sales Invoice", "", "default_print_format", NAME)
    p = erp.doc("POS Profile", ss.PROFILE)["data"]
    if p.get("print_format") != NAME:
        ss.manifest_restore("POS Profile", ss.PROFILE, "print_format", p.get("print_format"))
        r = erp.update("POS Profile", ss.PROFILE, {"print_format": NAME})
        assert "_error" not in r, r


def setup_purchase_prints() -> None:
    """The print of a Purchase Order and a Purchase Invoice: Product Name (and Generic Name), never the Item Code. One text (scripts/print/purchase_doc.html), installed as
    'Zunkiree Purchase Order' and 'Zunkiree Purchase Invoice' and made the default print format of each. Undo: the manifest entries delete the formats and the default setters."""
    html = open(os.path.join(HERE, "print", "purchase_doc.html"), encoding="utf-8").read()
    for dt in ("Purchase Order", "Purchase Invoice"):
        ss.ensure_doc("Print Format", "Zunkiree " + dt, {"doc_type": dt, "print_format_type": "Jinja", "custom_format": 1, "standard": "No", "disabled": 0, "html": html})
        ss.ensure_property(dt, "", "default_print_format", "Zunkiree " + dt)


if __name__ == "__main__":
    erp.login()
    setup_bill()
    setup_purchase_prints()
    print("bill and purchase prints installed")
