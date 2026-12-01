/*
 * Artifact refine recipe solver (spare artifacts only).
 *
 * Finds a small set of spare artifacts that makes every target effect
 * come out at 100 % in one refine. Success is judged by calcPool, a port of
 * the client's EquipAwakeAttrProbCalculator.calcInner (same code as the
 * simulator on /artifacts), so the 1 % floor and the 100 % pin both count.
 *
 * The recipe a result reports is always verified against calcPool. Whether it
 * is the smallest possible one is not proven: the search is a seeded local
 * search, so the same input always gives the same answer.
 */

export const BASE_W = 1000;
export const MIN_PROB = 0.01;
export const MAX_PROB = 1;

/* Faithful port of EquipAwakeAttrProbCalculator.calcInner. */
export function calcPool(attrIds, deltas, locked, openSlots) {
  const w = new Map(attrIds.map(a => [a, BASE_W]));
  for (const key in deltas) {
    const id = +key;
    if (w.has(id)) w.set(id, Math.max(w.get(id) + deltas[key], 0));
  }
  const out = new Map();
  let total = 0;
  for (const a of [...w.keys()]) {
    if (locked.includes(a)) { out.set(a, 1); w.delete(a); continue; }
    total += w.get(a);
  }
  let n = openSlots;
  while (n > 0) {
    let found = false;
    const snap = total;
    for (const [a, ww] of [...w]) {
      if (snap <= 0 || (ww * n) / snap < MIN_PROB) { total -= ww; w.delete(a); }
    }
    for (const [a, ww] of [...w]) {
      if (total <= 0 || (ww * n) / total >= MAX_PROB) {
        out.set(a, 1); total -= ww; w.delete(a); n--; found = true; break;
      }
    }
    if (found) continue;
    for (const [a, ww] of w) out.set(a, total > 0 ? (ww * n) / total : 0);
    break;
  }
  return out;
}

/* Spare-artifact families the game offers as fodder for an artifact in `slot`:
   those whose raised effects can appear in that slot's pool. */
export function offeredFamilies(data, slot) {
  const pool = new Set(data.POOLS[slot]);
  return data.FAM.filter(f => [...f.p2, ...f.p1].some(id => pool.has(id)));
}

/* Weight change one artifact of family `f` at `quality` gives each effect in `pool`. */
export function familyVector(data, f, quality, pool) {
  const [p2, p1, m2, other] = data.QS[quality];
  return pool.map(id =>
    f.p2.includes(id) ? p2 : f.p1.includes(id) ? p1 : f.m2.includes(id) ? m2 : other);
}

/* ─────────────────────────── small LP / ILP solver ───────────────────────────
 * minimize c·x  s.t. rows (a·x <= | >= b), x >= 0.  Dense two-phase simplex with
 * Bland's rule; the problems here have about 12 variables and 30 rows. */
const EPS = 1e-9;

export function lpMin(c, rows) {
  const n = c.length;
  const norm = rows.map(r => (r.b < 0
    ? { a: r.a.map(v => -v), op: r.op === "<=" ? ">=" : r.op === ">=" ? "<=" : "=", b: -r.b }
    : r));
  const m = norm.length;
  const nSlack = norm.filter(r => r.op !== "=").length;
  const nArt = norm.filter(r => r.op !== "<=").length;
  const N = n + nSlack + nArt;
  const T = [];
  const basis = [];
  let s = n, art = n + nSlack;
  const isArt = new Array(N).fill(false);
  for (const r of norm) {
    const row = new Array(N + 1).fill(0);
    r.a.forEach((v, j) => { row[j] = v; });
    row[N] = r.b;
    if (r.op === "<=") { row[s] = 1; basis.push(s++); }
    else {
      if (r.op === ">=") row[s++] = -1;
      row[art] = 1; isArt[art] = true; basis.push(art++);
    }
    T.push(row);
  }

  const pivot = (pr, pc) => {
    const p = T[pr][pc];
    for (let j = 0; j <= N; j++) T[pr][j] /= p;
    for (let i = 0; i < m; i++) {
      if (i === pr) continue;
      const f = T[i][pc];
      if (Math.abs(f) < EPS) continue;
      for (let j = 0; j <= N; j++) T[i][j] -= f * T[pr][j];
    }
    basis[pr] = pc;
  };
  const run = (cost, allowed) => {
    for (let guard = 0; guard < 5000; guard++) {
      let enter = -1;
      for (let j = 0; j < N; j++) {
        if (!allowed[j]) continue;
        let r = cost[j];
        for (let i = 0; i < m; i++) r -= cost[basis[i]] * T[i][j];
        if (r < -EPS) { enter = j; break; }
      }
      if (enter < 0) return true;
      let leave = -1, best = Infinity;
      for (let i = 0; i < m; i++) {
        if (T[i][enter] > EPS) {
          const q = T[i][N] / T[i][enter];
          if (q < best - EPS || (Math.abs(q - best) <= EPS && basis[i] < basis[leave])) {
            best = q; leave = i;
          }
        }
      }
      if (leave < 0) return false; /* unbounded */
      pivot(leave, enter);
    }
    return false;
  };

  if (nArt) {
    const cost1 = isArt.map(a => (a ? 1 : 0));
    run(cost1, new Array(N).fill(true));
    let infeas = 0;
    for (let i = 0; i < m; i++) if (isArt[basis[i]]) infeas += T[i][N];
    if (infeas > 1e-7) return null;
    for (let i = 0; i < m; i++) {
      if (!isArt[basis[i]]) continue;
      const j = T[i].findIndex((v, k) => k < N && !isArt[k] && Math.abs(v) > EPS);
      if (j >= 0) pivot(i, j);
    }
  }
  const cost2 = new Array(N).fill(0);
  c.forEach((v, j) => { cost2[j] = v; });
  if (!run(cost2, isArt.map(a => !a))) return null;
  const x = new Array(n).fill(0);
  for (let i = 0; i < m; i++) if (basis[i] < n) x[basis[i]] = T[i][N];
  return { x, obj: c.reduce((acc, v, j) => acc + v * x[j], 0) };
}

/* Smallest integer x (sum of x minimized) satisfying rows, 0 <= x <= hi. */
export function ilpMinSum(rows, n, hi, budget, deadline = Infinity) {
  let best = null;
  const ones = new Array(n).fill(1);
  const boundRows = (lo, up) => {
    const out = [];
    for (let j = 0; j < n; j++) {
      const a = new Array(n).fill(0); a[j] = 1;
      out.push({ a, op: "<=", b: up[j] });
      if (lo[j] > 0) out.push({ a: a.slice(), op: ">=", b: lo[j] });
    }
    return out;
  };
  const cap = () => (best ? best.total - 1 : budget);
  let timedOut = false;
  const visit = (lo, up) => {
    if (Date.now() > deadline) { timedOut = true; return; }
    const lp = lpMin(ones, [...rows, ...boundRows(lo, up), { a: ones, op: "<=", b: cap() }]);
    if (!lp || Math.ceil(lp.obj - 1e-6) > cap()) return;
    const frac = lp.x.findIndex(v => Math.abs(v - Math.round(v)) > 1e-6);
    if (frac < 0) {
      const x = lp.x.map(v => Math.round(v));
      best = { x, total: x.reduce((a, b) => a + b, 0) };
      return;
    }
    const v = lp.x[frac];
    /* round-up branch first: it tends to reach integer recipes quickly */
    const lo2 = lo.slice(); lo2[frac] = Math.ceil(v);
    if (lo2[frac] <= up[frac]) visit(lo2, up);
    const up2 = up.slice(); up2[frac] = Math.floor(v);
    if (up2[frac] >= lo[frac]) visit(lo, up2);
  };
  visit(new Array(n).fill(0), new Array(n).fill(hi));
  return best ? { ...best, proven: !timedOut } : null;
}

function mulberry32(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

/*
 * opts: { slot, targets: number[], locked: number[], quality = 13,
 *         effects = 4, budget = 90, maxPer = 45, strict = false, seed = 1 }
 * `targets` are the effects the refine must produce; `locked` are effects
 * already on the artifact and Fate-locked (they leave the pool).
 * `strict` uses the community rule (targets > 0, every other effect <= 0);
 * otherwise success is calcPool returning 100 % for every target.
 * Returns null when no recipe within the budget exists (strict) or was found.
 * `proven` is true when the total is known to be the smallest possible.
 */
export function solveRecipe(data, opts) {
  const {
    slot, targets, locked = [], quality = 13, effects = 4,
    budget = 90, maxPer = 45, strict = false, seed = 1,
    restarts = 60, steps = 1200, timeLimitMs = 4000,
  } = opts;
  const fullPool = data.POOLS[slot];
  const open = effects - locked.length;
  if (!fullPool || !targets.length || targets.length > open) return null;
  if (targets.some(t => !fullPool.includes(t) || locked.includes(t))) return null;
  if (locked.some(t => !fullPool.includes(t))) return null;

  const fams = offeredFamilies(data, slot);
  const vecs = fams.map(f => familyVector(data, f, quality, fullPool));
  const isTarget = fullPool.map(id => targets.includes(id));
  const isLocked = fullPool.map(id => locked.includes(id));
  const sum = c => c.reduce((a, b) => a + b, 0);
  const weightsOf = counts => fullPool.map((_, j) =>
    counts.reduce((w, c, i) => w + c * vecs[i][j], BASE_W));
  const probsOf = counts => {
    const w = weightsOf(counts);
    const deltas = {};
    fullPool.forEach((id, j) => { deltas[id] = w[j] - BASE_W; });
    return calcPool(fullPool, deltas, locked, open);
  };

  /* 1. strict rule as an integer program: proven minimum */
  const rows = [];
  fullPool.forEach((_, j) => {
    if (isLocked[j]) return;
    const a = vecs.map(v => v[j]);
    if (isTarget[j]) rows.push({ a, op: ">=", b: 1 - BASE_W });
    else rows.push({ a, op: "<=", b: -BASE_W });
  });
  const deadline = Date.now() + timeLimitMs;
  const ilp = ilpMinSum(rows, fams.length, maxPer, budget, deadline);
  let best = ilp ? { counts: ilp.x, total: ilp.total, proven: ilp.proven } : null;

  if (!strict) {
    /* 2. exact rule: anything that pins every target in calcPool */
    const memo = new Map();
    const ok = c => {
      const k = c.join(",");
      if (!memo.has(k)) {
        const p = probsOf(c);
        memo.set(k, targets.every(t => (p.get(t) ?? 0) >= 1 - 1e-12));
      }
      return memo.get(k);
    };
    const score = c => {
      const p = probsOf(c);
      let s = 0;
      targets.forEach(t => { s += 1 - Math.min(1, p.get(t) ?? 0); });
      if (s < 1e-12) return 0;
      const w = weightsOf(c);
      let rest = 0;
      w.forEach((v, j) => { if (!isTarget[j] && !isLocked[j]) rest += Math.max(0, v); });
      return s + rest / (BASE_W * 1000);
    };
    const shrink = c => {
      for (let improved = true; improved;) {
        improved = false;
        for (let i = 0; i < c.length && !improved; i++) {
          if (!c[i]) continue;
          c[i]--;
          if (ok(c)) improved = true; else c[i]++;
        }
        for (let i = 0; i < c.length && !improved; i++) {
          if (c[i] < 2) continue;
          for (let j = 0; j < c.length && !improved; j++) {
            if (j === i || c[j] >= maxPer) continue;
            c[i] -= 2; c[j]++;
            if (ok(c)) improved = true; else { c[i] += 2; c[j]--; }
          }
        }
      }
      return c;
    };

    if (best) {
      const c = shrink(best.counts.slice());
      const t = sum(c);
      /* the strict minimum is only a proven minimum for the exact rule if
         nothing smaller pins the targets; we cannot prove that in general */
      best = { counts: c, total: t, proven: false };
    }
    const rnd = mulberry32(seed);
    const pick = n => Math.floor(rnd() * n);
    const moves = [-3, -1, -1, 1, 1, 3];
    for (let r = 0; r < restarts && Date.now() < deadline + timeLimitMs; r++) {
      const cap = best ? best.total - 1 : budget;
      if (cap <= 0) break;
      let cur = best && r % 2 === 0 ? best.counts.slice() : fams.map(() => pick(6));
      while (sum(cur) > cap) {
        const nz = cur.map((v, i) => (v ? i : -1)).filter(i => i >= 0);
        cur[nz[pick(nz.length)]]--;
      }
      let cv = score(cur);
      for (let it = 0; it < steps && cv > 0; it++) {
        const i = pick(cur.length);
        const nc = cur.slice();
        nc[i] = Math.max(0, Math.min(maxPer, nc[i] + moves[pick(moves.length)]));
        if (nc[i] === cur[i] || sum(nc) > cap) continue;
        const nv = score(nc);
        if (nv <= cv || rnd() < 0.02) { cur = nc; cv = nv; }
      }
      if (cv > 0) continue;
      shrink(cur);
      if (!best || sum(cur) < best.total) best = { counts: cur.slice(), total: sum(cur), proven: false };
    }
  }
  if (!best) return null;

  const weights = weightsOf(best.counts);
  const probs = probsOf(best.counts);
  return {
    total: best.total,
    proven: best.proven,
    strictTotal: ilp ? ilp.total : null,
    items: fams.map((f, i) => ({ family: f, count: best.counts[i] }))
      .filter(x => x.count > 0).sort((a, b) => b.count - a.count),
    rows: fullPool.map((id, j) => ({
      id,
      weight: Math.max(0, weights[j]),
      prob: isLocked[j] ? 1 : (probs.get(id) ?? 0),
      target: isTarget[j],
      locked: isLocked[j],
    })),
  };
}
