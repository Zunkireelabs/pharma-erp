// Organization name -> that business's address. Only exact entries of the list can ever be returned.
function lookup(input, list) {
  const key = String(input || "").trim().toLowerCase();
  if (!key || !Object.prototype.hasOwnProperty.call(list, key)) return null; // own keys only: "constructor", "__proto__" are not businesses
  const url = list[key];
  return typeof url === "string" && url.startsWith("https://") ? url : null;
}
if (typeof module !== "undefined") module.exports = { lookup };
