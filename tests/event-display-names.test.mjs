import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { resolveEventLabel, validateEventDisplayNames } from "../src/utils/eventDisplayName.js";

const read = (path) => JSON.parse(readFileSync(new URL(path, import.meta.url), "utf8"));
const ev = (over = {}) => ({ id: 1, label: "Treasure Hunt · Phase 2", series: "treasure_hunt", ...over });

test("without a mapping the label is unchanged", () => {
  assert.equal(resolveEventLabel(ev(), {}), "Treasure Hunt · Phase 2");
  assert.equal(resolveEventLabel(ev(), { treasure_hunt: { name: null } }), "Treasure Hunt · Phase 2");
});

test("the name replaces the base and keeps the suffix", () => {
  assert.equal(resolveEventLabel(ev(), { treasure_hunt: { name: "X" } }), "X · Phase 2");
  assert.equal(resolveEventLabel(ev({ label: "Lucky Pin" }), { treasure_hunt: { name: "X" } }), "X");
});

test("a suffix that is only the event id is dropped", () => {
  assert.equal(resolveEventLabel(ev({ id: 201090001, label: "Event · 201090001" }), { treasure_hunt: { name: "X" } }), "X");
});

test("byEventId wins over the series name", () => {
  assert.equal(resolveEventLabel(ev({ label: "A" }), { treasure_hunt: { name: "X", byEventId: { 1: "Y" } } }), "Y");
});

test("validator flags unknown series and ids", () => {
  const errors = validateEventDisplayNames({ nope: { name: "X" }, treasure_hunt: { byEventId: { 9: "Y" } } }, [ev()]);
  assert.equal(errors.length, 2);
});

test("the shipped mapping is valid for the current export", () => {
  const mapping = read("../src/data/eventDisplayNames.json");
  const { events } = read("../src/data/generated/events.global.json");
  assert.deepEqual(validateEventDisplayNames(mapping, events), []);
});
