const test = require("node:test");
const assert = require("node:assert");
const { volumeLabel } = require("./settings.js");

test("uses 50 when no volume is given", () => {
  assert.strictEqual(volumeLabel({}), "Volume 50%");
});

test("shows the chosen volume", () => {
  assert.strictEqual(volumeLabel({ volume: 80 }), "Volume 80%");
});

test("zero means muted", () => {
  assert.strictEqual(volumeLabel({ volume: 0 }), "Muted");
});
