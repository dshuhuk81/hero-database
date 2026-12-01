import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import {
  calcPool, lpMin, ilpMinSum, offeredFamilies, familyVector, solveRecipe, suggestLocks, BASE_W,
} from "../src/utils/artifactRecipe.js";

const data = JSON.parse(fs.readFileSync(new URL("../src/data/artifact-recipe.json", import.meta.url), "utf8"));

function probsFor(slot, countsByKey, quality = 13, locked = [], effects = 4) {
  const pool = data.POOLS[slot];
  const deltas = {};
  pool.forEach(id => { deltas[id] = 0; });
  for (const [key, n] of Object.entries(countsByKey)) {
    const f = data.FAM.find(x => x.k === key);
    familyVector(data, f, quality, pool).forEach((v, j) => { deltas[pool[j]] += v * n; });
  }
  return { probs: calcPool(pool, deltas, locked, effects - locked.length), deltas };
}

function combos(pool) {
  const out = [];
  for (let a = 0; a < pool.length; a++) for (let b = a + 1; b < pool.length; b++)
    for (let c = b + 1; c < pool.length; c++) for (let d = c + 1; d < pool.length; d++)
      out.push([pool[a], pool[b], pool[c], pool[d]]);
  return out;
}

test("data matches the inline data on /artifacts", () => {
  const src = fs.readFileSync(new URL("../src/pages/artifacts.astro", import.meta.url), "utf8");
  const line = src.split("\n").find(l => l.startsWith("const D = "));
  const D = JSON.parse(line.slice("const D = ".length).replace(/;\s*$/, ""));
  assert.deepEqual(data.POOLS, D.POOLS);
  assert.deepEqual(data.FAM, D.FAM);
  assert.deepEqual(data.QS, D.QS);
  for (const id of Object.keys(D.STAT)) assert.equal(data.STAT[id].n, D.STAT[id].n);
});

test("calcPool: untouched pool spreads four slots evenly over twelve effects", () => {
  const p = calcPool(data.POOLS["1"], {}, [], 4);
  for (const id of data.POOLS["1"]) assert.ok(Math.abs(p.get(id) - 1 / 3) < 1e-12);
});

test("calcPool: locked effects are pinned and leave the pool", () => {
  const pool = data.POOLS["2"];
  const p = calcPool(pool, {}, [pool[0]], 3);
  assert.equal(p.get(pool[0]), 1);
  for (const id of pool.slice(1)) assert.ok(Math.abs(p.get(id) - 3 / 11) < 1e-12);
});

test("offered families: slot 1 excludes the two that cannot raise any slot 1 effect", () => {
  const keys = offeredFamilies(data, "1").map(f => f.k).sort();
  assert.ok(!keys.includes("12") && !keys.includes("14"));
  assert.equal(keys.length, 10);
});

test("lpMin and ilpMinSum solve a small textbook problem", () => {
  const rows = [{ a: [1, 2], op: ">=", b: 4 }, { a: [3, 1], op: ">=", b: 6 }];
  const lp = lpMin([1, 1], rows);
  assert.ok(Math.abs(lp.obj - 2.8) < 1e-9);
  const ilp = ilpMinSum(rows, 2, 45, 90);
  assert.equal(ilp.total, 3);
  assert.equal(ilp.proven, true);
  assert.equal(lpMin([1], [{ a: [1], op: "<=", b: -1 }]), null);
});

test("'targets > 0, rest <= 0' alone does not guarantee a target (1 % floor)", () => {
  /* a recipe the community rule accepts: P-DMG Bonus ends at weight 20 */
  const counts = { 13: 26, 22: 3, 33: 2, 11: 1, 21: 1, 23: 1, 24: 1, 31: 1, 32: 1 };
  const { probs, deltas } = probsFor("1", counts);
  const targets = [905, 918, 925, 949];
  for (const id of data.POOLS["1"]) {
    const w = BASE_W + deltas[id];
    if (targets.includes(id)) assert.ok(w > 0, "target weight positive");
    else assert.ok(w <= 0, "other weight not positive");
  }
  assert.equal(probs.get(925) ?? 0, 0, "P-DMG Bonus falls under the floor");
});

test("every recipe returned pins all of its targets", () => {
  for (const slot of ["1", "2", "3", "4"]) {
    const list = combos(data.POOLS[slot]).filter((_, i) => i % 25 === 0);
    for (const targets of list) {
      for (const strict of [true, false]) {
        const r = solveRecipe(data, { slot, targets, strict, timeLimitMs: 1500 });
        if (r.total == null) continue;
        const counts = Object.fromEntries(r.items.map(x => [x.family.k, x.count]));
        const { probs } = probsFor(slot, counts);
        for (const t of targets) assert.ok((probs.get(t) ?? 0) >= 1 - 1e-12, `slot ${slot} ${targets} ${t}`);
        assert.equal(r.total, r.items.reduce((a, x) => a + x.count, 0));
        assert.ok(r.total <= 90);
        assert.ok(r.items.every(x => x.count <= 45));
      }
    }
  }
});

test("exact rule never needs more artifacts than the strict rule", () => {
  for (const targets of combos(data.POOLS["3"]).filter((_, i) => i % 40 === 0)) {
    const r = solveRecipe(data, { slot: "3", targets, timeLimitMs: 1500 });
    if (r.total == null || r.strictTotal == null) continue;
    assert.ok(r.total <= r.strictTotal);
  }
});

test("same input gives the same recipe", () => {
  const opts = { slot: "4", targets: [1902, 919, 927, 928] };
  const a = solveRecipe(data, opts);
  const b = solveRecipe(data, opts);
  assert.equal(a.total, b.total);
  assert.deepEqual(a.items.map(x => [x.family.k, x.count]), b.items.map(x => [x.family.k, x.count]));
});

test("locked effects: three open slots, three targets", () => {
  const pool = data.POOLS["2"];
  const r = solveRecipe(data, { slot: "2", locked: [pool[0]], targets: pool.slice(1, 4) });
  assert.ok(r.total != null);
  const counts = Object.fromEntries(r.items.map(x => [x.family.k, x.count]));
  const { probs } = probsFor("2", counts, 13, [pool[0]]);
  for (const t of pool.slice(1, 4)) assert.ok((probs.get(t) ?? 0) >= 1 - 1e-12);
});

test("invalid input returns null", () => {
  assert.equal(solveRecipe(data, { slot: "1", targets: [] }), null);
  assert.equal(solveRecipe(data, { slot: "1", targets: [1902] }), null); /* not in slot 1 */
  assert.equal(solveRecipe(data, { slot: "9", targets: [905] }), null);
  const pool = data.POOLS["1"];
  assert.equal(solveRecipe(data, { slot: "1", locked: [pool[0]], targets: pool.slice(1, 5) }), null);
});

test("suggestLocks: impossible four-target goal gets working lock options", () => {
  const targets = [1901, 905, 906, 919]; /* ATK %, Hit Bonus, CRIT Rate, CRIT DMG Bonus on slot 1 */
  const none = solveRecipe(data, { slot: "1", targets });
  assert.equal(none.total, null);
  const sugs = suggestLocks(data, { slot: "1", targets });
  assert.ok(sugs.length > 0);
  for (let i = 1; i < sugs.length; i++) assert.ok(sugs[i - 1].lock.length <= sugs[i].lock.length);
  for (const s of sugs) {
    const rest = targets.filter(t => !s.lock.includes(t));
    const r = solveRecipe(data, { slot: "1", targets: rest, locked: s.lock });
    assert.ok(r.total != null && r.total <= s.total, "full search matches or beats the suggestion");
  }
});
