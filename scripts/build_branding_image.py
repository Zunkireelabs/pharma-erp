"""Builds the Zunkiree Pharma image zunkiree/pharma:v16.61.0-10 (ERPNext + branding app + working Get PDF). BUILD ONLY: it does not touch the running stack.
  python3 -I scripts/build_branding_image.py
1. copies the single-source brand files (scripts/brand.json, assets/logo-*.svg) into the app, 2. checks free disk (stops under 3 GB), 3. docker build,
4. prints the image size and the disk before and after."""
import os, shutil, subprocess, sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
APP = os.path.join(ROOT, "branding_app", "zunkiree_pharma")
PKG = os.path.join(APP, "zunkiree_pharma")
IMAGE = "zunkiree/pharma:v16.61.0-10"


def free_gb():
    st = os.statvfs("/System/Volumes/Data")
    return st.f_bavail * st.f_frsize / 1e9


def sync_brand_files():
    """brand.json and the logo file(s) it names (logo and tile_logo; today the same PNG) are copied into the app under their own file names; nothing else stays
    in public/images (the app's api.py builds /assets/zunkiree_pharma/images/<file name> from brand.json)."""
    import json
    shutil.copyfile(os.path.join(HERE, "brand.json"), os.path.join(PKG, "brand.json"))
    brand = json.load(open(os.path.join(HERE, "brand.json")))
    images = os.path.join(PKG, "public", "images")
    os.makedirs(images, exist_ok=True)
    wanted = {os.path.basename(brand[k]): brand[k] for k in ("logo", "tile_logo")}
    for old in os.listdir(images):
        if old not in wanted:
            os.remove(os.path.join(images, old))
    for name, rel in wanted.items():
        shutil.copyfile(os.path.join(ROOT, rel), os.path.join(images, name))


if __name__ == "__main__":
    before = free_gb()
    print(f"free disk before: {before:.1f} GB")
    if before < 3:
        sys.exit("STOP: under 3 GB free")
    sync_brand_files()
    r = subprocess.run(["docker", "build", "-f", os.path.join(ROOT, "frappe_docker", "Dockerfile.pharma"), "-t", IMAGE, os.path.join(ROOT, "branding_app")])
    after = free_gb()
    size = subprocess.run(["docker", "image", "inspect", IMAGE, "--format", "{{.Size}}"], capture_output=True, text=True).stdout.strip()
    print(f"build exit {r.returncode}; image {IMAGE} size {int(size or 0) / 1e9:.2f} GB (shares the 7.7 GB base); free disk after: {after:.1f} GB")
    sys.exit(r.returncode)
