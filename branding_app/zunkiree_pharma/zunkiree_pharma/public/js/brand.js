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
  // "Flow" (Frappe's assistant panel) is not used: the button is hidden in brand.css, here its toggle and the Ctrl+I shortcut are switched off too.
  function noFlow() {
    try { if (window.flow && typeof window.flow.toggle === "function") { window.flow.toggle = function () {}; } } catch (e) {}
  }
  noFlow(); setInterval(noFlow, 2000);
  document.addEventListener("DOMContentLoaded", patch);
  window.addEventListener("load", patch);
  new MutationObserver(patch).observe(document.documentElement, { childList: true, subtree: true });
})();
