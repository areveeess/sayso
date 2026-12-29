const test = require("node:test");
const assert = require("node:assert");
const { topScores } = require("./ranking.js");

test("returns the highest scores first", () => {
  assert.deepStrictEqual(topScores([5, 40, 100, 9], 2), [100, 40]);
});

test("does not change the original list", () => {
  const scores = [3, 1, 2];
  topScores(scores, 1);
  assert.deepStrictEqual(scores, [3, 1, 2]);
});
