function zkTs(date, time) {
  const t = String(time || "0:0:0").split(":"), s = String(t[2] || "0").split(".");
  const pad = (x, n) => String(x).padStart(n, "0");
  return String(date) + " " + pad(t[0], 2) + ":" + pad(t[1] || 0, 2) + ":" + pad(s[0], 2) + "." + String(s[1] || "0").padEnd(6, "0");
}
function zkIsNewest(thisStamp, otherStamps) { return otherStamps.every(o => o <= thisStamp); }
function zkPriceFor(isReturn, mrp) { return (!isReturn && Number(mrp) > 0) ? Number(mrp) : 0; }
