// src/utils/virtueSolver.js
// Pure placement logic shared by the Virtue Wizard and the hero pages.
// No DOM and no Node-only imports, so it runs in the browser, at build time and in node:test.
//
// Cells are addressed as "row,col" strings. A shape is a 0/1 matrix (as in virtues.json).
// Pieces cannot be rotated in the game, so every shape is placed exactly as given.

export const GRID_ROWS = 5;
export const GRID_COLS = 8;

const NODE_LIMIT = 400000;
const FIT_NODE_LIMIT = 200000;
const CANDIDATE_LIMIT = 4000;

/** Rarity order used as a tie-breaker (site labels: blue Common < purple Rare < gold Epic < red Legendary). */
export const RARITY_RANK = { blue: 1, purple: 2, gold: 3, red: 4 };

/** Bonus weights. Any 2-piece bonus outranks completing a 4-piece bonus. */
const BONUS_2 = 100;
const BONUS_4 = 20;

export function cellCount(shape) {
  return shape.reduce((sum, row) => sum + row.reduce((a, b) => a + b, 0), 0);
}

/** ASCII grid ('#' = unlocked) -> set of open cells, anchored top-left. */
export function gridToOpenCells(rows, maxRows = GRID_ROWS, maxCols = GRID_COLS) {
  const open = new Set();
  if (!rows) return open;
  for (let r = 0; r < rows.length && r < maxRows; r++) {
    const line = rows[r];
    for (let c = 0; c < line.length && c < maxCols; c++) {
      if (line[c] === "#") open.add(`${r},${c}`);
    }
  }
  return open;
}

/** Cells a shape would take at (r, c), or null if any cell is closed or taken. */
function cellsAt(shape, r, c, openCells, occupied) {
  const taken = [];
  for (let y = 0; y < shape.length; y++) {
    for (let x = 0; x < shape[y].length; x++) {
      if (!shape[y][x]) continue;
      const k = `${r + y},${c + x}`;
      if (!openCells.has(k) || occupied.has(k)) return null;
      taken.push(k);
    }
  }
  return taken;
}

/**
 * Wizard solver: groups of interchangeable pieces with a quota each; places as many as
 * possible (the largest pieces are tried first).
 * @param {{name: string, pieces: {shape:number[][]}[], quota: number}[]} groups
 * @param {Set<string>} openCells
 * @returns {{piece: any, g: number, cells: string[]}[]}
 */
export function solveGroups(groups, openCells, { rows = GRID_ROWS, cols = GRID_COLS } = {}) {
  const order = [];
  groups.forEach((grp, g) => grp.pieces.forEach((p) => order.push({ piece: p, g })));
  order.sort((a, b) => cellCount(b.piece.shape) - cellCount(a.piece.shape));
  const quotas = groups.map((grp) => grp.quota);
  const target = quotas.reduce((a, b) => a + b, 0);
  const counts = new Array(groups.length).fill(0);
  const occ = new Set();
  const current = [];
  let best = [];
  let nodes = 0;

  function rec(i) {
    if (nodes++ > NODE_LIMIT || best.length === target) return;
    if (i === order.length) {
      if (current.length > best.length) {
        best = current.map((p) => ({ piece: p.piece, g: p.g, cells: [...p.cells] }));
      }
      return;
    }
    const { piece, g } = order[i];
    if (counts[g] < quotas[g]) {
      const sh = piece.shape;
      for (let r = 0; r <= rows - sh.length; r++) {
        for (let c = 0; c <= cols - sh[0].length; c++) {
          const taken = cellsAt(sh, r, c, openCells, occ);
          if (!taken) continue;
          taken.forEach((k) => occ.add(k));
          counts[g]++;
          current.push({ piece, g, cells: taken });
          rec(i + 1);
          current.pop();
          counts[g]--;
          taken.forEach((k) => occ.delete(k));
          if (best.length === target) return;
        }
      }
    }
    rec(i + 1);
  }
  rec(0);
  return best;
}

/**
 * Place a fixed list of pieces; all of them or nothing.
 * @param {{shape:number[][]}[]} items
 * @returns {string[][] | null} cells per item (same order as `items`), or null if they do not all fit
 */
export function placeFixed(items, openCells, { rows = GRID_ROWS, cols = GRID_COLS } = {}) {
  const total = items.reduce((sum, it) => sum + cellCount(it.shape), 0);
  if (total > openCells.size) return null;
  const order = items.map((it, idx) => ({ it, idx })).sort((a, b) => cellCount(b.it.shape) - cellCount(a.it.shape));
  const result = new Array(items.length);
  const occ = new Set();
  let nodes = 0;

  function rec(i) {
    if (i === order.length) return true;
    if (nodes++ > FIT_NODE_LIMIT) return false;
    const { it, idx } = order[i];
    const sh = it.shape;
    for (let r = 0; r <= rows - sh.length; r++) {
      for (let c = 0; c <= cols - sh[0].length; c++) {
        const taken = cellsAt(sh, r, c, openCells, occ);
        if (!taken) continue;
        taken.forEach((k) => occ.add(k));
        result[idx] = taken;
        if (rec(i + 1)) return true;
        taken.forEach((k) => occ.delete(k));
      }
    }
    return false;
  }
  return rec(0) ? result : null;
}

/**
 * Set metadata from virtues.json: name -> { size, rarity }. Names that are not a set
 * (Valor, Faith, Wisdom, ...) are single virtues and are not in the map.
 */
export function buildSetInfo(virtues) {
  /** @type {Record<string, {size: number, rarity: string}>} */
  const info = {};
  for (const v of virtues) {
    if (v.type !== "set" || !v.set) continue;
    const entry = (info[v.set] ??= { size: 0, rarity: v.rarity });
    entry.size += 1;
  }
  return info;
}

function combinations(list, k) {
  if (k === 0) return [[]];
  if (list.length < k) return [];
  const out = [];
  list.forEach((item, i) => {
    for (const rest of combinations(list.slice(i + 1), k - 1)) out.push([item, ...rest]);
  });
  return out;
}

/**
 * Fit a real player build onto a grid, dropping what does not fit in this order:
 *   1. single virtues (no set bonus)
 *   2. lone pieces of a set (no bonus without a partner)
 *   3. the 4-piece bonus (a set falls back to its 2-piece bonus)
 *   4. whole sets, least popular first (rarity only breaks ties)
 * The kept selection is the one with the best bonuses that still fits; the full build wins when it fits.
 *
 * @param {{sets: {name: string, items: {name: string, shape: number[][]}[]}[]}} build
 * @param {Set<string>} openCells
 * @param {Record<string, {size: number, rarity: string}>} setInfo from buildSetInfo()
 * @param {{popularity?: Record<string, number>, rows?: number, cols?: number}} [opts]
 *        popularity: set name -> share (higher = keep longer); defaults to the order in build.sets
 * @returns {{
 *   complete: boolean,
 *   placements: {set: string, name: string, cells: string[]}[],
 *   dropped: {set: string, name: string, reason: "single" | "lone" | "bonus4" | "set"}[],
 *   sets: {name: string, kept: number, total: number, bonuses: number[]}[],
 * }}
 */
export function fitBuild(build, openCells, setInfo, opts = {}) {
  const dims = { rows: opts.rows ?? GRID_ROWS, cols: opts.cols ?? GRID_COLS };
  const popularity = opts.popularity ?? {};
  const names = build.sets.map((s) => s.name);
  const pop = (name) => popularity[name] ?? names.length - names.indexOf(name);

  // Everything fits: nothing to drop, not even lone pieces or single virtues.
  const everything = build.sets.flatMap((s) => s.items.map((it) => ({ set: s.name, it })));
  const allCells = placeFixed(everything.map((c) => c.it), openCells, dims);
  if (allCells) return summarize(build, setInfo, everything, allCells);

  const bonusSets = build.sets.filter((s) => setInfo[s.name] && s.items.length >= 2);
  // Fillers only take what is left over: a lone set piece (no partner, no bonus) ranks above single virtues.
  const lonePieces = build.sets
    .filter((s) => setInfo[s.name] && s.items.length < 2)
    .sort((a, b) => pop(b.name) - pop(a.name))
    .flatMap((s) => s.items.map((it) => ({ set: s.name, it })));
  const singles = build.sets.filter((s) => !setInfo[s.name]).flatMap((s) => s.items.map((it) => ({ set: s.name, it })));
  const fillers = [...lonePieces, ...singles];

  // Pieces a set can keep, with bonus thresholds from its size (2 -> one bonus, 4 -> two).
  const optionsFor = (s) => {
    const size = setInfo[s.name].size;
    const n = s.items.length;
    const ks = [0];
    for (let k = 2; k <= n; k++) if (k === 2 || (k === 4 && size === 4) || k === n) ks.push(k);
    return [...new Set(ks)];
  };

  // Score every k-vector (pieces kept per set) without looking at the grid yet.
  let vectors = [[]];
  for (const s of bonusSets) {
    const next = [];
    for (const v of vectors) for (const k of optionsFor(s)) next.push([...v, k]);
    vectors = next;
  }
  const scored = vectors.map((ks) => {
    let bonus = 0;
    let popScore = 0;
    let rarity = 0;
    let pieces = 0;
    ks.forEach((k, i) => {
      const s = bonusSets[i];
      const size = setInfo[s.name].size;
      if (k >= 2) {
        bonus += BONUS_2;
        popScore += pop(s.name);
        rarity += RARITY_RANK[setInfo[s.name].rarity] ?? 0;
      }
      if (k >= 4 && size === 4) bonus += BONUS_4;
      pieces += k;
    });
    return { ks, key: [bonus, popScore, rarity, pieces] };
  });
  scored.sort((a, b) => {
    for (let i = 0; i < 4; i++) if (a.key[i] !== b.key[i]) return b.key[i] - a.key[i];
    return 0;
  });

  let tested = 0;
  for (const { ks } of scored) {
    // Which pieces of a set are kept matters for the fit, so try the possible picks.
    const picks = bonusSets.map((s, i) => combinations(s.items, ks[i]));
    const cursor = picks.map(() => 0);
    const advance = () => {
      for (let i = cursor.length - 1; i >= 0; i--) {
        if (++cursor[i] < picks[i].length) return true;
        cursor[i] = 0;
      }
      return false;
    };
    do {
      if (tested++ > CANDIDATE_LIMIT) break;
      const main = [];
      bonusSets.forEach((s, i) => picks[i][cursor[i]].forEach((it) => main.push({ set: s.name, it })));
      let chosen = main;
      let cells = placeFixed(chosen.map((c) => c.it), openCells, dims);
      if (!cells) continue;
      // Lone pieces and single virtues only fill what is left, in that order; one that does not fit is skipped.
      for (const filler of fillers) {
        const more = placeFixed([...chosen, filler].map((c) => c.it), openCells, dims);
        if (more) {
          chosen = [...chosen, filler];
          cells = more;
        }
      }
      return summarize(build, setInfo, chosen, cells);
    } while (advance());
  }
  return summarize(build, setInfo, [], []);
}

function summarize(build, setInfo, chosen, cells) {
  const keptSet = new Set(chosen.map((c) => c.it));
  const placements = chosen.map((c, i) => ({ set: c.set, name: c.it.name, cells: cells[i] }));
  const dropped = [];
  const sets = [];
  for (const s of build.sets) {
    const kept = s.items.filter((it) => keptSet.has(it)).length;
    const info = setInfo[s.name];
    const bonuses = [];
    if (info) {
      if (kept >= 2) bonuses.push(2);
      if (kept >= 4 && info.size === 4) bonuses.push(4);
    }
    for (const it of s.items) {
      if (keptSet.has(it)) continue;
      let reason = "set";
      if (!info) reason = "single";
      else if (s.items.length === 1) reason = "lone";
      else if (kept === 0) reason = "set";
      else if (kept >= 2) reason = "bonus4";
      else reason = "lone";
      dropped.push({ set: s.name, name: it.name, reason });
    }
    sets.push({ name: s.name, kept, total: s.items.length, bonuses });
  }
  return { complete: dropped.length === 0, placements, dropped, sets };
}

/** Cell of a piece closest to the piece's center; used to put the label on one cell. */
function labelCellOf(cells) {
  const pts = cells.map((k) => k.split(",").map(Number));
  const cr = pts.reduce((a, p) => a + p[0], 0) / pts.length;
  const cc = pts.reduce((a, p) => a + p[1], 0) / pts.length;
  let best = 0;
  let bestD = Infinity;
  pts.forEach((p, i) => {
    const d = (p[0] - cr) ** 2 + (p[1] - cc) ** 2;
    if (d < bestD) {
      best = i;
      bestD = d;
    }
  });
  return cells[best];
}

/**
 * Turn placements into a row-major cell map for drawing.
 * Each cell: { open, piece (index into placements or -1), label (true on one cell per piece),
 *              join: { up, right, down, left } (neighbour cell belongs to the same piece) }.
 */
export function layoutPlacements(placements, openCells, { rows = GRID_ROWS, cols = GRID_COLS } = {}) {
  const owner = new Map();
  placements.forEach((pl, i) => pl.cells.forEach((k) => owner.set(k, i)));
  const labels = new Set(placements.map((pl) => labelCellOf(pl.cells)));
  const out = [];
  for (let r = 0; r < rows; r++) {
    const line = [];
    for (let c = 0; c < cols; c++) {
      const k = `${r},${c}`;
      const piece = owner.has(k) ? owner.get(k) : -1;
      const same = (rr, cc) => piece >= 0 && owner.get(`${rr},${cc}`) === piece;
      line.push({
        open: openCells.has(k),
        piece,
        label: labels.has(k),
        join: { up: same(r - 1, c), right: same(r, c + 1), down: same(r + 1, c), left: same(r, c - 1) },
      });
    }
    out.push(line);
  }
  return out;
}
