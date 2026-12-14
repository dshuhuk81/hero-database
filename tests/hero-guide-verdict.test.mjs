import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { buildVerdict } from "../scripts/hero-guide/verdict.mjs";
import { generateGuide } from "../scripts/hero-guide/generateGuide.mjs";
import { validateGuide } from "../scripts/hero-guide/validateGuide.mjs";

const read = (p) => JSON.parse(readFileSync(new URL(`../${p}`, import.meta.url), "utf8"));
const snapshot = read("src/data/guides/knowledge-snapshot.json");
const ratings = read("src/data/ratings/hero-ratings.json");
const invest = read("src/data/ratings/invest.json");
const SIX = { pveearly: "S", pvemidgame: "S", pveendgame: "S", pvpearly: "S", pvpmidgame: "S", pvpendgame: "S" };

test("no rating and no investment data gives no verdict", () => {
  assert.equal(buildVerdict({}), null);
  assert.equal(buildVerdict({ rating: { name: "X" }, invest: null }), null);
});

test("investment without a rating keeps the rating empty instead of guessing", () => {
  const v = buildVerdict({ rating: null, invest: { relicMin: 10, relicRec: 30, throne: 0 } });
  assert.equal(v.rating, null);
  assert.deepEqual(v.invest, { relicMin: 10, relicRec: 30, throne: 0 });
});

test("a complete rating is final, a partial one is marked provisional with its counts", () => {
  const full = buildVerdict({ rating: SIX }).rating;
  assert.deepEqual([full.overall, full.provisional, full.rated, full.total], ["S", false, 6, 6]);
  assert.deepEqual(full.contexts.map((c) => c.tier), ["S", "S", "S", "S", "S", "S"]);
  const partial = buildVerdict({ rating: { pveearly: "A", pvemidgame: "A" } }).rating;
  assert.equal(partial.provisional, true);
  assert.deepEqual([partial.rated, partial.total], [2, 6]);
  assert.deepEqual(partial.contexts.map((c) => c.tier), ["A", "A", null, null, null, null]);
});

test("an overall adjustment carries its reason", () => {
  const r = buildVerdict({ rating: { ...SIX, pveearly: "A", overallAdjustment: -1, overallReason: "Needs a rare partner" } }).rating;
  assert.equal(r.adjustment, -1);
  assert.equal(r.reason, "Needs a rare partner");
});

test("a guide verdict must match the rating data; an edited tier is reported", () => {
  const id = readdirSync(new URL("../src/data/guides/", import.meta.url)).find((f) => f.endsWith(".guide.json") && read(`src/data/guides/${f}`).verdict?.rating).replace(".guide.json", "");
  const hero = read(`src/data/heroes/${id}.json`);
  const effects = read(`src/data/guides/effects/${id}.effects.json`);
  const data = { rating: ratings[id], invest: invest[id] ?? null };
  const heroes = [hero];
  const guide = generateGuide({ hero, snapshot, date: "2026-01-01", effects, heroes, ratings: data });
  assert.deepEqual(validateGuide(guide, { hero, snapshot, effects, ratings: data }).errors, []);
  const edited = structuredClone(guide);
  edited.verdict.rating.overall = "D";
  assert.ok(validateGuide(edited, { hero, snapshot, effects, ratings: data }).errors.some((e) => e.code === "VERDICT_MISMATCH"));
});

test("a guide made without rating data has no verdict", () => {
  const hero = read("src/data/heroes/venus.json");
  assert.equal(generateGuide({ hero, snapshot, date: "2026-01-01" }).verdict, undefined);
});
