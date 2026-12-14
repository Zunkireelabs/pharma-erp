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
console.log("lookup ok");
