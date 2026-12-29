const test = require("node:test");
const assert = require("node:assert");
const { describe, daysInMonth } = require("./calendar.js");

test("writes the month as a word", () => {
  assert.strictEqual(describe("2026-03-15"), "15 March 2026");
});

test("handles December", () => {
  assert.strictEqual(describe("2026-12-01"), "1 December 2026");
});

test("knows leap years", () => {
  assert.strictEqual(daysInMonth(2028, 2), 29);
  assert.strictEqual(daysInMonth(2026, 2), 28);
});
