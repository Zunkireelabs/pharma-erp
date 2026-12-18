"""Item rules that must hold on every path (form, API, import): a Product Name is required, Generic Name is kept only for Medicine, and Product Name + Manufacturer is unique.
Required-for-Medicine (Generic Name, Manufacturer) is a form rule only (mandatory_depends_on is not evaluated by the server)."""
import frappe
from frappe import _


def before_validate(doc, method=None):
    # ERPNext's own Item.validate copies the code into an empty item_name, so this must run first
    if not (doc.item_name or "").strip():
        frappe.throw(_("Product Name is required"))


def validate(doc, method=None):
    doc.item_name = doc.item_name.strip()
    if doc.item_group != "Medicine":
        doc.custom_generic_name = None
    maker = (doc.default_item_manufacturer or "").strip().lower()
    clash = frappe.db.sql(
        """select name from `tabItem` where lower(trim(item_name)) = %s and lower(trim(ifnull(default_item_manufacturer, ''))) = %s and name != %s limit 1""",
        (doc.item_name.lower(), maker, doc.name))
    if clash:
        frappe.throw(_("Another item ({0}) already has the Product Name {1} with {2}").format(
            clash[0][0], frappe.bold(doc.item_name), frappe.bold(doc.default_item_manufacturer) if maker else _("no Manufacturer")))
