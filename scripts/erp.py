import json, os, sys, urllib.request, urllib.parse, http.cookiejar

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def secret(name):
    """A password from the environment, else from the untracked .env at the project root. Never has a default value written in a file."""
    if os.environ.get(name):
        return os.environ[name]
    try:
        for line in open(os.path.join(ROOT, ".env"), encoding="utf-8"):
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, _, val = line.partition("=")
                if k.strip() == name and val.strip():
                    return val.strip()
    except OSError:
        pass
    raise SystemExit(f"{name} is not set: put it in {os.path.join(ROOT, '.env')} (see .env.example) or in the environment")


def setting(name):
    """Like secret() but returns None when the value is not set (optional settings such as the shop details printed on the bill)."""
    try:
        return secret(name)
    except SystemExit:
        return None


def admin_password():
    return secret("ERP_ADMIN_PASSWORD")


def test_password():
    return secret("TEST_USER_PASSWORD")

BASE = os.environ.get("ERP_BASE", "http://127.0.0.1:8080")
HOST = os.environ.get("ERP_HOST")  # the site (address) to open when one server holds several; unset = the one site
cj = http.cookiejar.CookieJar()
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))


def call(method, path, body=None, params=None):
    url = BASE + path
    if params:
        url += "?" + urllib.parse.urlencode({k: json.dumps(v) if isinstance(v, (list, dict)) else v for k, v in params.items()})
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json", **({"Host": HOST} if HOST else {})})
    try:
        with op.open(req, timeout=120) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        txt = e.read().decode(errors="replace")
        try:
            j = json.loads(txt)
            msg = j.get("exception") or j.get("_server_messages") or txt[:500]
        except Exception:
            msg = txt[:500]
        return {"_error": e.code, "msg": str(msg)[:700]}


def raw(path):
    """A page or file of the site as bytes. Sends the site's name: without it a shared server answers for another site."""
    with urllib.request.urlopen(urllib.request.Request(BASE + path, headers={"Host": HOST} if HOST else {}), timeout=60) as r:
        return r.read()


def login():
    r = call("POST", "/api/method/login", {"usr": "Administrator", "pwd": admin_password()})
    assert r.get("message") == "Logged In", r


def get(doctype, **params):
    return call("GET", f"/api/resource/{urllib.parse.quote(doctype)}", params=params)


def doc(doctype, name):
    return call("GET", f"/api/resource/{urllib.parse.quote(doctype)}/{urllib.parse.quote(name)}")


def create(doctype, body):
    return call("POST", f"/api/resource/{urllib.parse.quote(doctype)}", body)


def update(doctype, name, body):
    return call("PUT", f"/api/resource/{urllib.parse.quote(doctype)}/{urllib.parse.quote(name)}", body)


def submit(doctype, name):
    d = doc(doctype, name)["data"]
    return call("POST", "/api/method/frappe.client.submit", {"doc": d})
