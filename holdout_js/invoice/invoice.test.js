const test = require("node:test");
const assert = require("node:assert");
const { invoiceTotal } = require("./invoice.js");

test("adds the amounts and the shipping", () => {
  const rows = [{ label: "Pens", amount: "12.50" }, { label: "Paper", amount: "7.50" }];
  assert.strictEqual(invoiceTotal(rows, 5), 25);
});

test("only shipping when there are no rows", () => {
  assert.strictEqual(invoiceTotal([], 5), 5);
});
