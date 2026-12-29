// Each row comes from a web form: { label, amount }
function invoiceTotal(rows, shipping) {
  let total = shipping;
  for (const row of rows) {
    total += row.amount;
  }
  return total;
}

module.exports = { invoiceTotal };
