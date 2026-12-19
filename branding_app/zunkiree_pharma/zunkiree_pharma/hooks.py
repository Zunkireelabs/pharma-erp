app_name = "zunkiree_pharma"
app_title = "Zunkiree ERP"
app_publisher = "Zunkiree"
app_description = "Branding for Zunkiree ERP"
app_email = "noreply@example.com"
app_license = "mit"

# Loaded on every desk page: replaces the ERPNext logo image and retitles the apps screen.
app_include_css = "/assets/zunkiree_pharma/css/brand.css?v=10"
app_include_js = "/assets/zunkiree_pharma/js/brand.js?v=10"

# Runs after Frappe has built the boot data: retitles the ERPNext app, gives it the Z logo, takes the other apps off the apps screen.
extend_bootinfo = ["zunkiree_pharma.api.extend_bootinfo"]

# Same filter for callers of the whitelisted API (/api/method/frappe.apps.get_apps).
override_whitelisted_methods = {"frappe.apps.get_apps": "zunkiree_pharma.api.get_apps"}

# Product Name required, Generic Name only for Medicine, Product Name + Manufacturer unique (zunkiree_pharma/items.py)
doc_events = {"Item": {"before_validate": "zunkiree_pharma.items.before_validate", "validate": "zunkiree_pharma.items.validate"}}
