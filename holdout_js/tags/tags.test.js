const test = require("node:test");
const assert = require("node:assert");
const { addTag } = require("./tags.js");

test("adds a new tag at the end", () => {
  assert.deepStrictEqual(addTag([{ name: "new" }], { name: "sale" }), [{ name: "new" }, { name: "sale" }]);
});

test("does not add the same tag twice", () => {
  assert.deepStrictEqual(addTag([{ name: "sale" }], { name: "sale" }), [{ name: "sale" }]);
});
