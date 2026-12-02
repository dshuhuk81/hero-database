import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import { resolveArtifactEffects } from "../src/utils/artifactEffects.js";

const data = JSON.parse(fs.readFileSync(new URL("../src/data/artifact-recipe.json", import.meta.url), "utf8"));
const heroDir = new URL("../src/data/heroes/", import.meta.url);

test("every hero's artifactEffects resolve against the slot pools", () => {
  for (const file of fs.readdirSync(heroDir).filter(f => f.endsWith(".json"))) {
    const hero = JSON.parse(fs.readFileSync(new URL(file, heroDir), "utf8"));
    assert.doesNotThrow(() => resolveArtifactEffects(data, hero.artifactEffects, hero.id), file);
  }
});

test("resolves names case-insensitively and counts unused lines", () => {
  const slots = resolveArtifactEffects(data, { 2: ["crit res", "Dodge Rate"] }, "t");
  assert.equal(slots.length, 1);
  assert.deepEqual(slots[0].effects.map(e => e.name), ["CRIT RES", "Dodge Rate"]);
  assert.equal(slots[0].unused, 2);
  assert.deepEqual(resolveArtifactEffects(data, undefined, "t"), []);
});

test("rejects typos, wrong slots, duplicates and too many effects", () => {
  assert.throws(() => resolveArtifactEffects(data, { 2: ["Didge Rate"] }), /unknown effect/);
  assert.throws(() => resolveArtifactEffects(data, { 2: ["CRIT Rate"] }), /cannot roll on this slot/);
  assert.throws(() => resolveArtifactEffects(data, { 1: ["ATK %", "ATK %"] }), /listed twice/);
  assert.throws(() => resolveArtifactEffects(data, { 5: [] }), /unknown artifact slot/);
  assert.throws(() => resolveArtifactEffects(data, {
    1: ["ATK %", "Hit Bonus", "CRIT Rate", "CRIT DMG Bonus", "M-DMG Bonus"],
  }), /at most 4/);
});
