app_name = "zunkiree_pharma"
app_title = "Zunkiree ERP"
app_publisher = "Zunkiree"
app_description = "Branding for Zunkiree ERP"
app_email = "noreply@example.com"
app_license = "mit"

# Loaded on every desk page: replaces the ERPNext logo image and retitles the apps screen.
app_include_css = "/assets/zunkiree_pharma/css/brand.css?v=11"
app_include_js = ["/assets/zunkiree_pharma/js/brand.js?v=11", "/assets/zunkiree_pharma/js/bs_dates.js?v=1"]

# The "business name + Change" box on the sign-in page, only on a site that has the two settings (tenant_settings.json)
update_website_context = ["zunkiree_pharma.api.website_context"]
web_include_js = ["/assets/zunkiree_pharma/js/login_box.js?v=1"]

# Runs after Frappe has built the boot data: retitles the ERPNext app, gives it the Z logo, takes the other apps off the apps screen.
extend_bootinfo = ["zunkiree_pharma.api.extend_bootinfo"]

# Same filter for callers of the whitelisted API (/api/method/frappe.apps.get_apps).
override_whitelisted_methods = {"frappe.apps.get_apps": "zunkiree_pharma.api.get_apps"}

# Product Name required, Generic Name only for Medicine, Product Name + Manufacturer unique (zunkiree_pharma/items.py)
from zunkiree_pharma.bs_dates import FIELDS as _BS_FIELDS  # B.S. dates beside the English dates (zunkiree_pharma/bs_dates.py: the one list of documents and fields)

doc_events = {"Item": {"before_validate": "zunkiree_pharma.items.before_validate", "validate": "zunkiree_pharma.items.validate"},
              **{dt: {"before_validate": "zunkiree_pharma.bs_dates.before_validate", "validate": "zunkiree_pharma.bs_dates.validate"} for dt in _BS_FIELDS}}
