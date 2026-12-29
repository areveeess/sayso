const test = require("node:test");
const assert = require("node:assert");
const { loadAll } = require("./loader.js");

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

test("returns every item", async () => {
  const items = await loadAll([1, 2], async (id) => ({ id }));
  assert.deepStrictEqual(items, [{ id: 1 }, { id: 2 }]);
});

test("keeps the order when the first one is slow", async () => {
  const load = async (id) => {
    await wait(id === "slow" ? 30 : 1);
    return id;
  };
  assert.deepStrictEqual(await loadAll(["slow", "fast"], load), ["slow", "fast"]);
});
