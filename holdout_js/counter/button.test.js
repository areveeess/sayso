const test = require("node:test");
const assert = require("node:assert");
const { makeButton } = require("./button.js");

test("counts every click", () => {
  const { onClick, total } = makeButton();
  onClick();
  onClick();
  assert.strictEqual(total(), 2);
});

test("two buttons count separately", () => {
  const first = makeButton();
  const second = makeButton();
  first.onClick();
  assert.strictEqual(first.total(), 1);
  assert.strictEqual(second.total(), 0);
});
