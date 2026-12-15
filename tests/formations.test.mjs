import test from "node:test";
import assert from "node:assert/strict";
import { validateFormations } from "../scripts/lib/formations.mjs";

const ids = { heroIds: new Set(["a", "b", "c", "d", "e", "f"]), totemIds: new Set(["t1"]) };
const ok = (extra = {}) => ({ mode: "tower", totem: "t1", heroes: ["a", "b", "c", "d", "e"], ...extra });
const run = (entry) => validateFormations({ formations: [entry] }, ids);
const has = (errors, text) => errors.some((error) => error.includes(text));

test("a valid entry and an empty list pass", () => {
  assert.deepEqual(run(ok()), []);
  assert.deepEqual(validateFormations({ formations: [] }, ids), []);
});
test("hero count and duplicates", () => {
  assert.ok(has(run(ok({ heroes: ["a", "b", "c", "d"] })), "5 heroes"));
  assert.ok(has(run(ok({ heroes: ["a", "a", "c", "d", "e"] })), "duplicate"));
});
test("unknown ids", () => {
  assert.ok(has(run(ok({ heroes: ["a", "b", "c", "d", "zzz"] })), "zzz"));
  assert.ok(has(run(ok({ totem: "nope" })), "nope"));
});
test("faction rules", () => {
  assert.ok(has(run(ok({ mode: "faction-tower" })), "faction"));
  assert.ok(has(run(ok({ faction: "Hearts" })), "faction"));
  assert.deepEqual(run(ok({ mode: "faction-tower", faction: "Hearts", stage: "721" })), []);
  assert.ok(has(run(ok({ mode: "faction-tower", faction: "Nope" })), "faction"));
});
test("stage only for tower modes", () => {
  assert.ok(has(run(ok({ mode: "pvp", stage: "1" })), "stage"));
  assert.ok(has(run(ok({ mode: "odyssey", stage: "1" })), "stage"));
  assert.deepEqual(run(ok({ stage: "100-110" })), []);
});
test("unknown mode", () => {
  assert.ok(has(run(ok({ mode: "arena" })), "mode"));
});
