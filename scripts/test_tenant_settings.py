"""Tests of the per-site settings applied on every deploy, and of the two server scripts. No ERPNext needed: `python3 scripts/test_tenant_settings.py`."""
import contextlib, io, json, os, subprocess, sys, tempfile, types

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "branding_app", "zunkiree_pharma"))
from zunkiree_pharma import tenant_settings as ts

CMS = "cms.erp.zunkireelabs.com"
# the real site folder names on the server, as printed by the live deploy's backup step (run 52933943153, 2026-12-31)
LIVE_SITES = [CMS, "frontend", "nexa.erp.zunkireelabs.com"]
FIELD = "accounting_dimensions_section"


def fake_frappe(site, folder):
    """Just what tenant_settings uses. `setters` = the hidden flags of the Property Setters."""
    ns = types.SimpleNamespace
    setters = {f"{dt}-{FIELD}-hidden": "1" for dt in ts.PROJECT_FORMS}
    os.makedirs(os.path.join(folder, "private"), exist_ok=True)
    with open(os.path.join(folder, "site_config.json"), "w") as f:
        json.dump({"db_name": "x"}, f)

    def update_site_config(key, value):
        with open(os.path.join(folder, "site_config.json")) as f:
            conf = json.load(f)
        conf.pop(key, None) if value == "None" else conf.__setitem__(key, value)
        with open(os.path.join(folder, "site_config.json"), "w") as f:
            json.dump(conf, f)

    def get_doc(doctype, name):
        doc = ns(value=setters[name])
        doc.save = lambda **kw: setters.__setitem__(name, doc.value)
        return doc

    def get_meta(dt):
        return ns(get_field=lambda fn: ns(hidden=int(setters.get(f"{dt}-{FIELD}-hidden", 0))))

    frappe = ns(local=ns(site=site), get_site_path=lambda *p: os.path.join(folder, *p), get_doc=get_doc, get_meta=get_meta,
                db=ns(get_value=lambda doctype, name, field: setters.get(name), commit=lambda: None),
                clear_cache=lambda **kw: None)
    sys.modules["frappe"] = frappe
    sys.modules["frappe.installer"] = ns(update_site_config=update_site_config)
    return setters


def config(folder):
    with open(os.path.join(folder, "site_config.json")) as f:
        return json.load(f)


def rejected(data):
    with tempfile.NamedTemporaryFile("w", suffix=".json") as f:
        json.dump(data, f)
        f.flush()
        try:
            ts.load(f.name)
        except ValueError:
            return True
    return False


def test_reader():
    listed = ts.load()
    assert list(listed) == LIVE_SITES
    assert listed[LIVE_SITES[2]] == {"site_config": {"business_name": "Nexa", "start_page_url": "https://erp.zunkireelabs.com"}}
    start = "https://erp.zunkireelabs.com"
    assert listed[CMS] == {"site_config": {"zk_show_flow": 1, "business_name": "cms", "start_page_url": start}, "show_project": True}
    assert listed["frontend"] == {"site_config": {"business_name": "Frontend", "start_page_url": start}}
    assert rejected({CMS: {"show_projects": True}}), "a typo must not be silently ignored"
    assert rejected({CMS: {"site_config": {"db_password": "x"}}}), "only our own zk_ keys"


def test_apply_twice_and_undo():
    with tempfile.TemporaryDirectory() as folder:
        setters = fake_frappe(CMS, folder)
        assert ts.apply(dry_run=1) is None
        assert set(setters.values()) == {"1"} and "zk_show_flow" not in config(folder), "dry run changes nothing"
        ts.apply()
        assert set(setters.values()) == {"0"} and config(folder) == {"db_name": "x", **ts.load()[CMS]["site_config"]}
        manifest = os.path.join(folder, "private", ts.MANIFEST)
        first = open(manifest).read()
        ts.apply()
        assert set(setters.values()) == {"0"} and config(folder)["zk_show_flow"] == 1
        assert open(manifest).read() == first, "the second run must not overwrite the values from before the first"
        ts.undo()
        assert set(setters.values()) == {"1"} and config(folder) == {"db_name": "x"} and not os.path.exists(manifest)


def test_unlisted_site_untouched():
    with tempfile.TemporaryDirectory() as folder:
        setters = fake_frappe("another.erp.zunkireelabs.com", folder)
        ts.apply()
        assert set(setters.values()) == {"1"} and config(folder) == {"db_name": "x"} and os.listdir(os.path.join(folder, "private")) == []


def test_apply_fails_loudly_when_still_hidden():
    with tempfile.TemporaryDirectory() as folder:
        fake_frappe(CMS, folder)
        sys.modules["frappe"].get_meta = lambda dt: types.SimpleNamespace(get_field=lambda fn: None)
        try:
            ts.apply()
        except RuntimeError:
            return
        raise AssertionError("must raise when the section is still not shown")


def run_script(script, sites, listed=None, bench_exit=0):
    """Runs a server script in a pretend bench folder. Returns (exit code, output, bench calls)."""
    with tempfile.TemporaryDirectory() as d:
        for s in sites:
            os.makedirs(os.path.join(d, "sites", s))
        os.makedirs(os.path.join(d, "env", "bin"))
        with open(os.path.join(d, "env", "bin", "python"), "w") as f:
            # listed=None: the list really is read from the repo's tenant_settings.json
            reader = f'exec "{sys.executable}" "{ts.__file__}"' if listed is None else f'echo "{" ".join(listed)}"'
            f.write(f'#!/bin/sh\nif [ "$1" = -m ]; then {reader}; else echo "{" ".join(sites)}"; fi\n')
        with open(os.path.join(d, "bench"), "w") as f:
            f.write('#!/bin/sh\necho "$*" >> calls\n'
                    'case "$*" in *list-apps*) echo zunkiree_pharma;; '
                    f'*migrate*|*execute*) echo "Updating DocTypes for erpnext : [=] 1%"; echo "after the bar"; exit {bench_exit};; esac\n')
        for p in ("bench", "env/bin/python"):
            os.chmod(os.path.join(d, p), 0o755)
        with open(os.path.join(ROOT, "scripts", script)) as f:
            r = subprocess.run(["bash", "-s"], stdin=f, cwd=d, capture_output=True, text=True,
                               env={**os.environ, "PATH": d + os.pathsep + os.environ["PATH"], "PROD_DOMAIN": "x.example"})
        calls = open(os.path.join(d, "calls")).read() if os.path.exists(os.path.join(d, "calls")) else ""
        return r.returncode, r.stdout + r.stderr, calls


def test_migrate_log_and_failure():
    code, out, calls = run_script("deploy_sites.sh", ["a", "b"])
    assert code == 0 and calls.count("migrate") == 2
    assert "Updating DocTypes" not in out and "after the bar" in out, "the progress bar cuts off the Actions log"
    assert run_script("deploy_sites.sh", ["a", "b"], bench_exit=1)[0] != 0, "a failed migrate must still fail the deploy"


def test_apply_script():
    code, out, calls = run_script("apply_tenant_settings.sh", ["cms", "frontend"], listed=["cms"])
    assert code == 0 and "--site cms execute zunkiree_pharma.tenant_settings.apply" in calls and "frontend" not in calls, out
    code, out, calls = run_script("apply_tenant_settings.sh", ["frontend"], listed=["cms"])
    assert code != 0 and "no such site" in out and calls == "", "a listed site that is missing stops the deploy"
    assert run_script("apply_tenant_settings.sh", ["cms"], listed=["cms"], bench_exit=1)[0] != 0


def test_real_list_on_the_live_site_names():
    code, out, calls = run_script("apply_tenant_settings.sh", LIVE_SITES)
    assert code == 0, out
    assert calls.splitlines() == [f"--site {s} {c}" for s in LIVE_SITES for c in ("execute zunkiree_pharma.tenant_settings.apply", "clear-cache")], calls
    sys.path.insert(0, os.path.join(ROOT, "scripts"))
    import cms_target
    assert cms_target.LIVE_SITE in ts.load()
    with tempfile.TemporaryDirectory() as folder:  # frontend gets the box and nothing else
        setters = fake_frappe("frontend", folder)
        ts.apply()
        assert set(setters.values()) == {"1"} and config(folder) == {"db_name": "x", **ts.load()["frontend"]["site_config"]}
    for site in ["another.erp.zunkireelabs.com"]:
        with tempfile.TemporaryDirectory() as folder:
            setters = fake_frappe(site, folder)
            ts.apply()
            assert set(setters.values()) == {"1"} and config(folder) == {"db_name": "x"}, site


def test_name_that_does_not_match_fails_loudly():
    code, out, calls = run_script("apply_tenant_settings.sh", ["cms", "frontend", "nexa.erp.zunkireelabs.com"])
    assert code != 0 and f"ERROR: {CMS}" in out and calls == "", out


def test_already_set_by_hand_writes_nothing():
    """Live today: infra set the flag and showed Project by hand, so the first run must change nothing."""
    with tempfile.TemporaryDirectory() as folder:
        setters = fake_frappe(CMS, folder)
        setters.update({name: "0" for name in setters})
        for key, value in ts.load()[CMS]["site_config"].items():
            sys.modules["frappe.installer"].update_site_config(key, value)

        def never(*args, **kwargs):
            raise AssertionError("wrote something")
        sys.modules["frappe.installer"].update_site_config = sys.modules["frappe"].get_doc = never
        ts.apply()
        assert os.listdir(os.path.join(folder, "private")) == []


def test_failure_half_way_then_run_again():
    with tempfile.TemporaryDirectory() as folder:
        setters = fake_frappe(CMS, folder)
        real = sys.modules["frappe"].get_doc

        def breaks(doctype, name):
            if name.startswith("Purchase Order"):
                raise OSError("database went away")
            return real(doctype, name)
        sys.modules["frappe"].get_doc = breaks
        try:
            ts.apply()
            raise AssertionError("must fail")
        except OSError:
            pass
        sys.modules["frappe"].get_doc = real
        ts.apply()
        assert set(setters.values()) == {"0"} and config(folder)["zk_show_flow"] == 1
        ts.undo()
        assert set(setters.values()) == {"1"} and config(folder) == {"db_name": "x"}, "undo still has the first values"


def test_deploy_runs_it_after_migrate_and_a_failure_is_not_hidden():
    with open(os.path.join(ROOT, ".github", "workflows", "deploy.yml")) as f:
        text = f.read()
    line = "docker compose exec -T backend bash -s < scripts/apply_tenant_settings.sh\n"
    assert "set -e" in text and text.index("< scripts/deploy_sites.sh\n") < text.index(line), "after backup and migrate"
    assert "If this fails:" in text


def test_undo_with_nothing_recorded_says_so():
    with tempfile.TemporaryDirectory() as folder:
        setters = fake_frappe(CMS, folder)
        setters.update({name: "0" for name in setters})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            ts.undo()
        assert out.getvalue() == "nothing recorded, nothing changed\n", out.getvalue()
        assert set(setters.values()) == {"0"} and config(folder) == {"db_name": "x"}


def test_bad_list_stops_the_deploy_before_the_server():
    with open(os.path.join(ROOT, ".github", "workflows", "deploy.yml")) as f:
        checks = f.read().split("\n  deploy:\n")[0]
    assert "run: python3 branding_app/zunkiree_pharma/zunkiree_pharma/tenant_settings.py\n" in checks


def test_real_list_each_site_gets_its_own_name_and_twice_changes_nothing():
    for site, name in zip(LIVE_SITES, ("cms", "Frontend", "Nexa")):
        with tempfile.TemporaryDirectory() as folder:
            fake_frappe(site, folder)
            ts.apply()
            first = config(folder)
            assert first["business_name"] == name and first["start_page_url"] == "https://erp.zunkireelabs.com", site

            def never(*args, **kwargs):
                raise AssertionError("second run wrote something")
            sys.modules["frappe.installer"].update_site_config = sys.modules["frappe"].get_doc = never
            ts.apply()
            assert config(folder) == first


def test_a_listed_name_with_no_site_fails_loudly():
    code, out, calls = run_script("apply_tenant_settings.sh", [CMS, "frontend", "nexa"])
    assert code != 0 and "ERROR: nexa.erp.zunkireelabs.com" in out and "--site nexa" not in calls, out


def test_box_can_be_switched_off_from_the_list():
    """Taking a site off the list leaves its settings; an empty name in the list switches the box off (website_context needs a name)."""
    with tempfile.TemporaryDirectory() as folder:
        fake_frappe(LIVE_SITES[2], folder)
        ts.apply()
        real = ts.load
        ts.load = lambda: {LIVE_SITES[2]: {"site_config": {"business_name": ""}}}
        try:
            ts.apply()
        finally:
            ts.load = real
        assert config(folder)["business_name"] == ""


if __name__ == "__main__":
    failed = 0
    for name, test in list(globals().items()):
        if name.startswith("test_"):
            try:
                test()
                print("PASS", name)
            except Exception as e:
                failed += 1
                print("FAIL", name, type(e).__name__, str(e)[:300])
    sys.exit(1 if failed else 0)
