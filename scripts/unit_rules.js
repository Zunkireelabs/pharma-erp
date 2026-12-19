// Unit rules shared by the purchase Client Scripts (Task 18). Pure functions, tested with Node.
// MRP per piece from the MRP typed for the unit that was bought: the row's own conversion factor (pieces in that unit; 1 when blank or 0).
function zkMrpPiece(mrp, cf) {
  const f = Number(cf) > 0 ? Number(cf) : 1;
  return Math.round((Number(mrp) || 0) / f * 10000) / 10000;
}
// "" when the unit is fine; a message when the row's unit is not the item's stock unit and is missing from the item's unit table.
function zkUnitProblem(itemCode, uom, stockUom, tableUoms) {
  if (!itemCode || !uom || uom === stockUom) { return ""; }
  return (tableUoms || []).indexOf(uom) >= 0 ? "" : "The unit " + uom + " is not in the unit table of " + itemCode + ". Add it on the item (UOMs tab) with its pieces, or pick another unit.";
}
// The two boxes on the Item form ("Pcs per Strip", "Strips per Box") fill the unit table: Strip = Pcs per Strip, Box = Pcs per Strip x Strips per Box.
// rows: [{uom, conversion_factor}]. Returns {error, rows}. Whole numbers only. Both boxes empty changes nothing. Strips per Box without Pcs per Strip is refused.
// Rows of other units (Bottle, ...) are left alone; an existing Box row is left alone while Strips per Box is empty.
function zkUnitRows(rows, pcsPerStrip, stripsPerBox) {
  const p = Math.floor(Number(pcsPerStrip) || 0), s = Math.floor(Number(stripsPerBox) || 0);
  if (s > 0 && p <= 0) { return {error: "Fill 'Pcs per Strip' first: a Box is counted in Strips.", rows: rows}; }
  if (p <= 0) { return {error: "", rows: rows}; }
  const out = rows.filter(r => r.uom !== "Strip" && !(s > 0 && r.uom === "Box"));
  out.push({uom: "Strip", conversion_factor: p});
  if (s > 0) { out.push({uom: "Box", conversion_factor: p * s}); }
  return {error: "", rows: out};
}
// Receipt row made from a Purchase Order: Purchase qty starts as the PO qty and the supplier bill rate as the PO rate (bonus stays 0).
// Returns only the boxes that are empty (blank, 0), rate first so the row's price is never recalculated with an empty rate; null when nothing is to be filled.
function zkPoPrefill(r) {
  if (!r || !r.item_code || !r.purchase_order_item || !(Number(r.qty) > 0)) { return null; }
  const v = {};
  if (!(Number(r.custom_bill_rate) > 0)) { v.custom_bill_rate = Number(r.rate) || 0; }
  if (!(Number(r.custom_paid_qty) > 0)) { v.custom_paid_qty = Number(r.qty); }
  return Object.keys(v).length ? v : null;
}
