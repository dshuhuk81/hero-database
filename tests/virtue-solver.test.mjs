import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import {
  buildSetInfo,
  fitBuild,
  gridToOpenCells,
  layoutPlacements,
  placeFixed,
  solveGroups,
} from "../src/utils/virtueSolver.js";

const read = (path) => JSON.parse(readFileSync(new URL(path, import.meta.url), "utf8"));
const domino = { shape: [[1, 1]] };
const dot = { shape: [[1]] };
const open = (rows) => gridToOpenCells(rows, 10, 10);
const dims = { rows: 10, cols: 10 };

const setInfo = { A: { size: 4, rarity: "gold" }, B: { size: 2, rarity: "purple" } };
const build = () => ({
  sets: [
    { name: "A", items: [1, 2, 3, 4].map((n) => ({ name: `A ${n}`, ...domino })) },
    { name: "B", items: [1, 2].map((n) => ({ name: `B ${n}`, ...domino })) },
    { name: "Valor", items: [{ name: "Valor", ...dot }] },
  ],
});
const names = (result) => result.dropped.map((d) => d.name).sort();

test("gridToOpenCells reads '#' cells and clips to the grid", () => {
  assert.deepEqual([...open(["#.", ".#"])].sort(), ["0,0", "1,1"]);
  assert.equal(gridToOpenCells(["####"], 5, 2).size, 2);
  assert.equal(gridToOpenCells(undefined).size, 0);
});

test("solveGroups places up to the quota and reports what does not fit", () => {
  const groups = [{ name: "A", pieces: [domino, domino, domino], quota: 3 }];
  assert.equal(solveGroups(groups, open(["####", "##.."])).length, 3);
  assert.equal(solveGroups(groups, open(["####"])).length, 2);
});

test("placeFixed places all pieces or none", () => {
  const cells = placeFixed([domino, domino], open(["####"]), dims);
  assert.equal(cells.length, 2);
  assert.equal(new Set(cells.flat()).size, 4);
  assert.equal(placeFixed([domino, domino, domino], open(["####"]), dims), null);
  // enough cells in total, but no room for the shape
  assert.equal(placeFixed([domino], open(["#.", ".#"]), dims), null);
});

test("fitBuild keeps the whole build when it fits", () => {
  const r = fitBuild(build(), open(["####", "####", "####", "#..."]), setInfo, dims);
  assert.equal(r.complete, true);
  assert.equal(r.placements.length, 7);
  assert.deepEqual(r.dropped, []);
});

test("fitBuild drops single virtues first", () => {
  const r = fitBuild(build(), open(["####", "####", "####"]), setInfo, dims);
  assert.equal(r.complete, false);
  assert.deepEqual(r.dropped, [{ set: "Valor", name: "Valor", reason: "single" }]);
  assert.equal(r.sets.find((s) => s.name === "A").bonuses.join(), "2,4");
});

test("fitBuild gives up a 4-piece bonus before any 2-piece bonus", () => {
  const r = fitBuild(build(), open(["####", "####"]), setInfo, dims);
  assert.equal(r.sets.find((s) => s.name === "A").kept, 2);
  assert.equal(r.sets.find((s) => s.name === "B").kept, 2);
  assert.deepEqual(names(r), ["A 3", "A 4", "Valor"].sort());
  assert.ok(r.dropped.filter((d) => d.set === "A").every((d) => d.reason === "bonus4"));
});

test("fitBuild drops the least popular set when only one bonus fits", () => {
  const popularity = { A: 10, B: 50 };
  const r = fitBuild(build(), open(["##", "##"]), setInfo, { ...dims, popularity });
  assert.equal(r.sets.find((s) => s.name === "B").kept, 2);
  assert.equal(r.sets.find((s) => s.name === "A").kept, 0);
  assert.ok(r.dropped.filter((d) => d.set === "A").every((d) => d.reason === "set"));

  const other = fitBuild(build(), open(["##", "##"]), setInfo, { ...dims, popularity: { A: 90, B: 5 } });
  assert.equal(other.sets.find((s) => s.name === "A").kept, 2);
});

test("fitBuild breaks popularity ties by rarity", () => {
  const r = fitBuild(build(), open(["##", "##"]), setInfo, { ...dims, popularity: { A: 10, B: 10 } });
  assert.equal(r.sets.find((s) => s.name === "A").kept, 2); // gold beats purple
});

test("fitBuild drops a lone set piece (no bonus without a partner) when space is short", () => {
  const lone = {
    sets: [
      { name: "A", items: [1, 2].map((n) => ({ name: `A ${n}`, ...domino })) },
      { name: "B", items: [{ name: "B 1", ...domino }] },
    ],
  };
  const r = fitBuild(lone, open(["####"]), setInfo, dims);
  assert.deepEqual(r.dropped, [{ set: "B", name: "B 1", reason: "lone" }]);
  // with room for everything the lone piece stays
  assert.equal(fitBuild(lone, open(["######"]), setInfo, dims).complete, true);
});

test("pieces are never rotated", () => {
  const l = { shape: [[1, 0], [1, 1]] };
  assert.ok(placeFixed([l], open(["#.", "##"]), dims));
  assert.equal(placeFixed([l], open(["##", ".#"]), dims), null); // would fit only when turned
  assert.equal(placeFixed([{ shape: [[1, 1]] }], open(["#", "#"]), dims), null);
});

test("fitBuild keeps a lone set piece before single virtues", () => {
  const mixed = {
    sets: [
      { name: "A", items: [1, 2].map((n) => ({ name: `A ${n}`, ...domino })) },
      { name: "B", items: [{ name: "B 1", ...domino }] },
      { name: "Valor", items: [{ name: "Valor", ...dot }] },
    ],
  };
  // 6 cells: A pair (4) + the lone domino (2) leave no room for the dot, so the single virtue goes
  const r = fitBuild(mixed, open(["######"]), setInfo, dims);
  assert.deepEqual(names(r), ["Valor"]);
  assert.equal(r.dropped[0].reason, "single");
  // 5 cells: the dot fits but the lone domino does not, so the lone piece goes
  const tight = fitBuild(mixed, open(["#####"]), setInfo, dims);
  assert.deepEqual(tight.dropped, [{ set: "B", name: "B 1", reason: "lone" }]);
});

test("committed builds keep at least one set bonus on Divine I and III", () => {
  const builds = read("../src/data/generated/player-builds.json");
  const grids = read("../src/data/virtueGrids.json");
  const info = buildSetInfo(read("../src/data/virtues.json"));
  for (const [heroId, data] of Object.entries(builds)) {
    if (!grids[heroId] || !data.virtueBuilds?.length) continue;
    const popularity = Object.fromEntries(data.virtues.map((v) => [v.name, v.pct]));
    for (const stage of ["divine1", "divine3"]) {
      const r = fitBuild(data.virtueBuilds[0], gridToOpenCells(grids[heroId][stage]), info, { popularity });
      assert.ok(r.sets.some((s) => s.bonuses.length > 0), `${heroId} ${stage}: no set bonus left`);
    }
  }
});

test("layoutPlacements marks owner, joins and one label per piece", () => {
  const openCells = open(["####"]);
  const r = fitBuild({ sets: [{ name: "B", items: [{ name: "B 1", ...domino }] }] }, openCells, setInfo, dims);
  const map = layoutPlacements(r.placements, openCells, { rows: 1, cols: 4 });
  const row = map[0];
  const used = row.filter((c) => c.piece === 0);
  assert.equal(used.length, 2);
  assert.equal(used.filter((c) => c.label).length, 1);
  assert.ok(used.some((c) => c.join.right) && used.some((c) => c.join.left));
  assert.equal(row.filter((c) => c.piece === -1 && c.open).length, 2);
});

test("every committed build fits the Divine V grid and is fully placed there", () => {
  const builds = read("../src/data/generated/player-builds.json");
  const grids = read("../src/data/virtueGrids.json");
  const info = buildSetInfo(read("../src/data/virtues.json"));
  let checked = 0;
  for (const [heroId, data] of Object.entries(builds)) {
    if (!grids[heroId]) continue;
    for (const b of data.virtueBuilds ?? []) {
      const r = fitBuild(b, gridToOpenCells(grids[heroId].divine5), info);
      assert.equal(r.complete, true, `${heroId}: ${r.dropped.map((d) => d.name).join(", ")} do not fit Divine V`);
      checked++;
    }
  }
  assert.ok(checked > 20);
});
