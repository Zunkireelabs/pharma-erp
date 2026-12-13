"""Which business the setup scripts build for. Defaults = today's test site, so nothing changes unless these are set.
TENANT_COMPANY / TENANT_ABBR: company name and its short code; TENANT_PREFIX: start of every setup record's name ("" for a real shop);
TENANT_DEMO=0: create NO dummy data (test users, test customers, test items)."""
import os

COMPANY = os.environ.get("TENANT_COMPANY", "Test Pharmacy")
ABBR = os.environ.get("TENANT_ABBR", "TP")
PREFIX = os.environ.get("TENANT_PREFIX", "TEST-")
DEMO = os.environ.get("TENANT_DEMO", "1") != "0"
