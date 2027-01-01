// The business's name with "Change" (back to the start page), above the sign-in fields. Only on a site whose site_config has business_name and
// start_page_url: api.website_context puts them in a hidden tag at the end of the page. Found by the form, not the address: the sign-in page also answers on "/".
(function () {
 function draw() {
  const meta = document.querySelector("#zk-business"), fields = document.querySelector("section.for-login .page-card-body");
  if (!meta || !fields) return;
  const box = document.createElement("div"), tick = document.createElement("span"), name = document.createElement("strong"), change = document.createElement("a");
  box.className = "zk-business";
  box.style.cssText = "display:flex;align-items:center;gap:10px;padding:12px 14px;border:1px solid #dcdce0;border-radius:10px;background:#f7f7f8";
  tick.textContent = "\u2713";
  tick.setAttribute("aria-hidden", "true");
  name.textContent = meta.dataset.name;
  change.textContent = "Change";
  change.href = meta.dataset.start;
  change.style.cssText = "margin-left:auto;text-decoration:underline";
  box.append(tick, name, change);
  fields.prepend(box);
 }
 if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", draw); else draw();
})();
