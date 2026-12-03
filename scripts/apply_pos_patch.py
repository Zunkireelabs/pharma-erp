"""Applies / checks the Zunkiree Pharma patch (a patched copy of ERPNext's POS screen file, mounted over the original).

  python3 -I scripts/apply_pos_patch.py          apply (recreates backend + frontend containers, data is kept)
  python3 -I scripts/apply_pos_patch.py --check  only check
"""
import hashlib, json, os, subprocess, sys, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
PWD = os.path.join(ROOT, "frappe_docker", "pwd.yml")
ENVFILE = os.path.join(ROOT, ".env")  # compose reads the database and admin passwords from here (not written in pwd.yml)
OVERRIDE = os.path.join(ROOT, "frappe_docker", "pos-patch.override.yml")
PATCHED = os.path.join(HERE, "pos_patch", "point-of-sale.bundle.patched.js")
ORIGINAL = os.path.join(HERE, "pos_patch", "point-of-sale.bundle.original.js")
PROJECT = "pharma-erp"
CONTAINERS = ["pharma-erp-backend-1", "pharma-erp-frontend-1"]
BUNDLE_DIR = "/home/frappe/frappe-bench/apps/erpnext/erpnext/public/dist/js/"
MARKER = "/* ZUNKIREE-POS-PATCH v2 */"
URL = "http://127.0.0.1:8080"
LAST_MESSAGE = ""


def _sh(*a):
    return subprocess.run(a, capture_output=True, text=True)


def bundle_name():
    r = _sh("docker", "exec", CONTAINERS[0], "cat", "assets/assets.json")
    return json.loads(r.stdout)["point-of-sale.bundle.js"].rsplit("/", 1)[1]


def served_text():
    return urllib.request.urlopen(f"{URL}/assets/erpnext/dist/js/{bundle_name()}", timeout=30).read().decode("utf-8", "replace")


def is_applied(compose_files=None, marker=MARKER):
    """True if the patched file is mounted and served. compose_files=[...] checks the compose files statically
    (used to prove the plain pwd.yml does NOT carry the patch). Reason is left in LAST_MESSAGE."""
    global LAST_MESSAGE
    fix = f"Re-apply with: python3 -I scripts/apply_pos_patch.py (it uses {OVERRIDE}; start containers with both pwd.yml and pos-patch.override.yml)."
    if compose_files is not None:
        cmd = ["docker", "compose", "--env-file", ENVFILE, "-p", PROJECT]
        for f in compose_files:
            cmd += ["-f", f]
        r = _sh(*cmd, "config")
        if r.returncode or "point-of-sale.bundle.patched.js" not in r.stdout:
            LAST_MESSAGE = f"POS patch missing: these compose files do not mount the patched file. {fix}"
            return False
        LAST_MESSAGE = "compose files mount the patch"
        return True
    for c in CONTAINERS:
        r = _sh("docker", "inspect", c, "--format", "{{range .Mounts}}{{.Source}}={{.Destination}}\n{{end}}")
        if not any(l.startswith(PATCHED + "=") or l.endswith("point-of-sale.bundle.patched.js=" + BUNDLE_DIR + bundle_name()) for l in r.stdout.splitlines()):
            LAST_MESSAGE = f"POS patch missing: {c} has no patched bundle mounted (containers were recreated or ERPNext updated). {fix}"
            return False
    if marker not in served_text():
        LAST_MESSAGE = f"POS patch missing: the served POS file has no marker {marker}. {fix}"
        return False
    LAST_MESSAGE = "patch mounted in both containers and served"
    return True


def apply():
    """Checks the running bundle is the one the patch was made from, then recreates backend + frontend with the override."""
    name = bundle_name()
    cur = _sh("docker", "exec", CONTAINERS[0], "md5sum", BUNDLE_DIR + name).stdout.split()[0]
    if is_applied():
        return True
    # The original inside the container is hidden once mounted, so compare against the saved original only when not mounted.
    if cur != hashlib.md5(open(ORIGINAL, "rb").read()).hexdigest():
        raise SystemExit(f"STOP: ERPNext's POS file {name} is not the one the patch was built from. Rebuild the patch from the new file first.")
    if name not in open(OVERRIDE).read():
        raise SystemExit(f"STOP: {OVERRIDE} names a different bundle than {name}; update it.")
    r = _sh("docker", "compose", "--env-file", ENVFILE, "-p", PROJECT, "-f", PWD, "-f", OVERRIDE, "up", "-d", "--force-recreate", "--no-deps", "backend", "frontend")
    print(r.stdout, r.stderr)
    return r.returncode == 0


if __name__ == "__main__":
    if "--check" in sys.argv:
        ok = is_applied()
        print(LAST_MESSAGE)
        sys.exit(0 if ok else 1)
    ok = apply()
    print("applied" if ok else "FAILED")
    sys.exit(0 if ok else 1)
