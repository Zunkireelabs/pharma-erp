// Purchase checks shared by the purchase Client Scripts (2026-12-04). Pure functions, tested with Node.
// "" when the receipt row is fine; otherwise what the staff member must do. Only medicines are checked (group "Medicine"): a bag or gloves has no expiry or MRP.
function zkReceiptRowProblem(r) {
  if (!r || !r.item_code || r.item_group !== "Medicine") { return ""; }
  if (!r.custom_expiry_date) { return "enter the Expiry date (the date printed on the pack)."; }
  if (!(Number(r.custom_mrp_strip) > 0)) { return "enter the MRP per unit bought (open the row with the pencil): the selling price comes from it."; }
  return "";
}
// The Required By date of a Purchase Order when the staff member left it empty: the order's own date, else today. Never blocks.
function zkRequiredBy(headerDate, orderDate, today) { return headerDate || orderDate || today || ""; }
// "" when the supplier's bill number is filled in.
function zkBillNoProblem(billNo) {
  return String(billNo || "").trim() ? "" : "Enter the Supplier Invoice No: the number printed on the supplier's paper bill.";
}
