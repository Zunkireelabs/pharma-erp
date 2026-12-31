"""Where the CMS Construction demo scripts may run: exactly the local demo (Mac mode) or the live demo site (live mode), never another business."""
import os, sys

LIVE_SITE = "cms.erp.zunkireelabs.com"
LIVE = {"ERP_BASE": "http://frontend:8080", "ERP_HOST": LIVE_SITE, "SITE": LIVE_SITE, "TENANT_COMPANY": "CMS Construction",
        "TENANT_ABBR": "CMSC", "TENANT_PREFIX": "", "TENANT_DEMO": "0", "SHOP_ADDRESS": "-"}
MAC_BASES = ("http://127.0.0.1:8081", "http://localhost:8081")


def mode(env):
    """"live", "mac" or None."""
    if all(env.get(k) == v for k, v in LIVE.items()):
        return "live"
    if env.get("ERP_BASE") in MAC_BASES and env.get("SITE") == "cms" and env.get("TENANT_COMPANY") == "CMS Construction" and not env.get("ERP_HOST"):
        return "mac"
    return None


def guard():
    m = mode(os.environ)
    if not m:
        sys.exit("REFUSED: not the CMS demo site. On the Mac: `source scripts/cms_env.sh`. Live: set exactly " +
                 " ".join(f'{k}="{v}"' for k, v in LIVE.items()))
    if m == "live" and not os.environ.get("ERP_ADMIN_PASSWORD"):
        sys.exit("REFUSED: live mode takes ERP_ADMIN_PASSWORD from the environment only")
    return m


def guard_if_cms():
    """For the setup scripts shared with other businesses: as soon as cms is named anywhere, the target must be exact."""
    if any("cms" in os.environ.get(k, "").lower() for k in ("TENANT_COMPANY", "SITE", "ERP_HOST")):
        guard()
