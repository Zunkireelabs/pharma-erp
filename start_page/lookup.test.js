// node start_page/lookup.test.js
const assert = require("assert");
const { lookup } = require("./lookup.js");
const list = JSON.parse(require("fs").readFileSync(__dirname + "/businesses.json", "utf8"));
const NEXA = list.nexa;
assert.strictEqual(lookup("nexa", list), NEXA);
assert.strictEqual(lookup("  NeXa  ", list), NEXA);                 // spaces and capitals
for (const bad of ["", "   ", null, undefined, "unknown", "nexa.evil.com", "../", "../nexa", "nexa/", "nexa?x=1", "https://evil.com",
                   "constructor", "__proto__", "toString", "hasOwnProperty", "nexa ", "ne xa", "nexa\n.evil.com"]) {
  if (bad === "nexa ") { assert.strictEqual(lookup(bad, list), NEXA); continue; } // trailing space is trimmed: same business
  assert.strictEqual(lookup(bad, list), null, "must not redirect: " + JSON.stringify(bad));
}
assert.strictEqual(lookup("x", { x: "http://plain.example" }), null);   // only https addresses
assert.strictEqual(lookup("x", { x: 5 }), null);
for (const url of Object.values(list)) assert.ok(/^https:\/\/([a-z0-9-]+\.erp|pharma-inventory)\.zunkireelabs\.com$/.test(url), "list entry is not <name>.erp.zunkireelabs.com (or the old pharma-inventory address): " + url);
// the live entries lead to exactly these addresses
assert.strictEqual(lookup("nexa", list, "erp.zunkireelabs.com"), "https://nexa.erp.zunkireelabs.com");
assert.strictEqual(lookup("frontend", list, "erp.zunkireelabs.com"), "https://pharma-inventory.zunkireelabs.com");
assert.strictEqual(lookup("cms", list, "erp.zunkireelabs.com"), "https://cms.erp.zunkireelabs.com");
assert.strictEqual(lookup(" CMS ", list, "erp.zunkireelabs.com"), "https://cms.erp.zunkireelabs.com");
for (const bad of ["cm", "cmss", "cms/", "cms.erp.zunkireelabs.com", "cms.evil.com"]) assert.strictEqual(lookup(bad, list, "erp.zunkireelabs.com"), null, bad);
assert.ok(!JSON.stringify(list).includes("127.0.0.1"), "a local address is in the public list");
// local mock-up on the Mac (start_page.local.json, outside this public folder): plain http to 127.0.0.1, only when the page is opened on 127.0.0.1
const local = JSON.parse(require("fs").readFileSync(__dirname + "/../start_page.local.json", "utf8"));
const HERE = "127.0.0.1";
assert.strictEqual(lookup("cms", local, HERE), "http://127.0.0.1:8081");
assert.strictEqual(lookup("CMS ", local, HERE), "http://127.0.0.1:8081");
assert.strictEqual(lookup("pharmacy", local, HERE), "http://127.0.0.1:8080");
for (const host of ["erp.zunkireelabs.com", "localhost", "127.0.0.1.evil.com", "", undefined])
  assert.strictEqual(lookup("cms", local, host), null, "local address followed from a page on " + host);
for (const bad of ["frontend", "cms/", "cms.evil.com", "//evil.com", "http://127.0.0.1:8081"]) assert.strictEqual(lookup(bad, local, HERE), null, bad);
for (const url of ["http://127.0.0.1.evil.com", "http://127.0.0.1:8081@evil.com", "http://127.0.0.1:8081/x", "http://localhost:8081", "http://plain.example"])
  assert.strictEqual(lookup("x", { x: url }, HERE), null, url);
console.log("lookup ok");
