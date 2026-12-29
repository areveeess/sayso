const test = require("node:test");
const assert = require("node:assert");
const { parseNumbers, average } = require("./numbers.js");

test("reads every number", () => {
  assert.deepStrictEqual(parseNumbers("10,20,30"), [10, 20, 30]);
});

test("average of the numbers", () => {
  assert.strictEqual(average("10,20,30"), 20);
});

test("average of nothing is 0", () => {
  assert.strictEqual(average(""), 0);
});
