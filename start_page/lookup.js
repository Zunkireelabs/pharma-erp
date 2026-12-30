// Organization name -> that business's address. Only exact entries of the list can ever be returned.
function lookup(input, list, pageHost) {
  const key = String(input || "").trim().toLowerCase();
  if (!key || !Object.prototype.hasOwnProperty.call(list, key)) return null; // own keys only: "constructor", "__proto__" are not businesses
  const url = list[key];
  // https only; plain http only for this computer's own address, and only when the page itself is opened there (the local mock-up)
  const local = pageHost === "127.0.0.1" && /^http:\/\/127\.0\.0\.1:\d+$/.test(url);
  return typeof url === "string" && (url.startsWith("https://") || local) ? url : null;
}
if (typeof module !== "undefined") module.exports = { lookup };
