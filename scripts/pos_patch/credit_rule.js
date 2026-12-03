function zkCreditRefusal(customer, unpaid, phone) {
  if (!(unpaid > 0.005)) return "";
  if (!customer || customer === "Walk-in") return "Walk-in customers must pay in full. Pick or create a customer with a phone number to sell on credit.";
  if (!phone) return "This customer has no phone number. Add a phone number to the customer before selling on credit.";
  return "";
}
