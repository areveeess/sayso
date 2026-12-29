import test from "node:test";
import assert from "node:assert";
import { rename } from "./profile.mjs";

test("returns a renamed copy", () => {
  const user = { name: "Asha", address: { city: "Pune", updatedBy: "Asha" } };
  const copy = rename(user, "Ravi");
  assert.deepStrictEqual(copy, { name: "Ravi", address: { city: "Pune", updatedBy: "Ravi" } });
});

test("does not change the original user", () => {
  const user = { name: "Asha", address: { city: "Pune", updatedBy: "Asha" } };
  rename(user, "Ravi");
  assert.deepStrictEqual(user, { name: "Asha", address: { city: "Pune", updatedBy: "Asha" } });
});
