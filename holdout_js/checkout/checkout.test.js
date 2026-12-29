const test = require("node:test");
const assert = require("node:assert");
const { checkout } = require("./checkout.js");

test("small orders pay for delivery", () => {
  assert.strictEqual(checkout(["tea", "cake"]), 92.5);
});

test("delivery is free from 500 rupees", () => {
  assert.strictEqual(checkout(Array(13).fill("cake")), 520);
});
