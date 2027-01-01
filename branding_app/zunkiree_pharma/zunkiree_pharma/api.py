"""Branding only. Reads the brand values (name, logo, tile_logo) from brand.json, which is a copy of the project's scripts/brand.json made at image build time."""
import json
import os
import re
from html import escape

import frappe
from frappe.utils import cint

HERE = os.path.dirname(os.path.abspath(__file__))
ASSET = "/assets/zunkiree_pharma/images/"
OUR_APP = "erpnext"  # the app whose dock (Setup, Accounts, Selling, ...) we keep; it is shown as the product


def brand():
    with open(os.path.join(HERE, "brand.json"), encoding="utf-8") as f:
        return json.load(f)


def asset_url(path):
    return ASSET + os.path.basename(path)


def filter_apps(apps):
    """Only the product's own entry, retitled and with the tile logo. Other apps (Framework, ...) are dropped."""
    b = brand()
    return [{**a, "title": b["name"], "logo": asset_url(b["tile_logo"])} for a in apps or [] if a.get("name") == OUR_APP]


def rebrand_app_data(app_data):
    """The boot data behind the apps screen and the left rail: the product entry gets the brand title and Z logo (its dock is untouched);
    every other app leaves the apps screen but stays in the list, so things that look an app up by name still work."""
    b = brand()
    for a in app_data or []:
        if a.get("app_name") == OUR_APP:
            a["app_title"] = b["name"]
            a["app_logo_url"] = asset_url(b["tile_logo"])
            a["on_apps_screen"] = True
        else:
            a["on_apps_screen"] = False
    return app_data


def extend_bootinfo(bootinfo):
    b = brand()
    bootinfo["app_data"] = rebrand_app_data(bootinfo.get("app_data"))
    bootinfo["zunkiree_brand"] = {"name": b["name"], "tile_logo": asset_url(b["tile_logo"]),
                                "show_flow": cint(frappe.conf.get("zk_show_flow")) == 1}  # per site: bench --site <site> set-config zk_show_flow 1


def website_context(context):
    """The business's name and the start page's address, for the "Change" box on the sign-in page (public/js/login_box.js). Per site and off
    unless site_config has both business_name and start_page_url. Only these two values reach the page."""
    name, start = frappe.conf.get("business_name"), str(frappe.conf.get("start_page_url") or "")
    if not name or not re.match(r"https://|http://127\.0\.0\.1(:\d+)?(/|$)", start):
        return None
    # body_include, not head_include: the sign-in page's template replaces the head block
    tag = f'<div id="zk-business" data-name="{escape(str(name))}" data-start="{escape(start)}" hidden></div>'
    return {"body_include": (context.get("body_include") or "") + tag}


@frappe.whitelist()
def get_apps():
    import frappe.apps

    return filter_apps(frappe.apps.get_apps())
