// Zunkiree Pharma branding: the boot data carries tile_logo (see zunkiree_pharma.api.extend_bootinfo).
(function () {
  function brand() { return (window.frappe && frappe.boot && frappe.boot.zunkiree_brand) || null; }
  function patch() {
    const b = brand();
    if (!b) return;
    const apps = frappe.boot.apps_data && frappe.boot.apps_data.apps;
    if (apps) {
      frappe.boot.apps_data.apps = apps.filter(a => a.name === "erpnext").map(a => Object.assign({}, a, { title: b.name, logo: b.tile_logo }));
    }
    document.querySelectorAll('img[src*="erpnext-logo"]').forEach(i => { i.src = b.tile_logo; });
  }
  // "Flow" (Frappe's assistant panel) is off unless the site's config turns it on (zk_show_flow): brand.css hides the button, here its toggle
  // and the Ctrl+I shortcut are switched off too.
  function noFlow() {
    if (brand() && brand().show_flow) { document.documentElement.classList.add("zk-flow"); return; }
    try { if (window.flow && typeof window.flow.toggle === "function") { window.flow.toggle = function () {}; } } catch (e) {}
  }
  noFlow(); setInterval(noFlow, 2000);
  // The user's own home: the POS screen for a counter person (Sales User who is not a System Manager), Setup Home for everyone else.
  const HOME = "/desk/setup/home", POS = "/desk/selling/point-of-sale";
  function homeFor(roles) { return roles.includes("Sales User") && !roles.includes("System Manager") ? POS : HOME; }
  // Where to send a visitor who has just opened the site: only the apps screen (/ or /desk, a single useless tile) is replaced; any other page is left alone.
  function landing(path, roles) {
    if (!roles || !roles.length) return "";
    const p = String(path).replace(/\/+$/, "");
    return p === "/desk" || p === "" ? homeFor(roles) : "";
  }
  window.zkBrand = { landing: landing, homeFor: homeFor };
  function rolesNow() {
    const f = window.frappe;
    return (f && ((f.boot && f.boot.user && f.boot.user.roles) || f.user_roles)) || [];
  }
  // The roles may not be filled in yet when the page has just loaded, so look again for a few seconds.
  function openOnHome() {
    let tries = 0;
    const t = setInterval(function () {
      const to = landing(window.location.pathname, rolesNow());
      if (to) { clearInterval(t); window.location.replace(to); }
      else if (++tries > 40 || ["", "/desk"].indexOf(window.location.pathname.replace(/\/+$/, "")) < 0) { clearInterval(t); }
    }, 250);
  }
  openOnHome();
  // Links to ERPNext/Frappe documentation ("Learn more" and similar) must not exist in the page: remove them as they appear.
  const DOC_LINK = 'a[href*="docs.frappe.io"],a[href*="docs.erpnext.com"],a[href*="frappe.io"],a[href*="erpnext.com"],a[href*="frappeframework.com"],a[href*="frappemail.com"]';
  function stripDocLinks(root) {
    (root.querySelectorAll ? root.querySelectorAll(DOC_LINK) : []).forEach(function (a) { a.remove(); });
  }
  stripDocLinks(document);
  new MutationObserver(function () { stripDocLinks(document); }).observe(document.documentElement, { childList: true, subtree: true });
  // Item links show the product name only, never "CODE: name" (ERPNext's own formatter in utils.js adds the code). The code is automatic and not for staff.
  function itemName(value, doc) { return (doc && doc.item_name) || value; }
  function itemLinks() {
    const f = window.frappe;
    if (f && f.form && f.form.link_formatters && f.form.link_formatters.Item !== itemName) { f.form.link_formatters.Item = itemName; }
  }
  itemLinks(); setInterval(itemLinks, 2000);
  // The Z logo (the dock's "shell-header" link) normally opens the apps screen (/desk): send it to the user's own home instead.
  document.addEventListener("click", function (e) {
    const a = e.target && e.target.closest && e.target.closest("a.shell-header");
    if (!a) return;
    e.preventDefault();
    e.stopPropagation();
    window.location.assign(homeFor(rolesNow()));
  }, true);
})();
