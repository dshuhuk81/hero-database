/**
 * Screenshot recognition for the Roster Check page.
 * Pure functions on raw RGBA pixel buffers so they run in the browser and in Node tests.
 * Only erasable TypeScript syntax (no enums) so Node can run it with --experimental-strip-types.
 */

export interface RawImage {
  data: Uint8ClampedArray | Uint8Array;
  width: number;
  height: number;
}

export interface Rect {
  x: number;
  y: number;
  w: number;
  h: number;
}

/** Width / height of a hero card in the hero list (measured on a real screenshot: 41 x 54). */
export const CARD_ASPECT = 41 / 54;

/** Matching resolution. */
export const MATCH_W = 40;
export const MATCH_H = 53;

// ---------------------------------------------------------------------------
// Grid detection
// ---------------------------------------------------------------------------

type Run = [number, number];

function findRuns(profile: ArrayLike<number>, threshold: number, minLen: number, maxGap: number): Run[] {
  const runs: Run[] = [];
  let start = -1;
  for (let i = 0; i < profile.length; i++) {
    if (profile[i] > threshold) {
      if (start < 0) start = i;
    } else if (start >= 0) {
      runs.push([start, i - 1]);
      start = -1;
    }
  }
  if (start >= 0) runs.push([start, profile.length - 1]);
  const merged: Run[] = [];
  for (const run of runs) {
    const last = merged[merged.length - 1];
    if (last && run[0] - last[1] - 1 <= maxGap) last[1] = run[1];
    else merged.push([run[0], run[1]]);
  }
  return merged.filter((r) => r[1] - r[0] + 1 >= minLen);
}

function median(values: number[]): number {
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.floor(sorted.length / 2)];
}

/**
 * Finds the full hero cards of a hero-list screenshot, row-major.
 * Cards cut off at the top or bottom edge of the list are skipped (they show up in the next screenshot).
 */
export function detectCardGrid(img: RawImage): Rect[] {
  const step = Math.max(1, Math.floor(img.width / 400));
  const mw = Math.floor(img.width / step);
  const mh = Math.floor(img.height / step);
  const mask = new Uint8Array(mw * mh);
  for (let y = 0; y < mh; y++) {
    for (let x = 0; x < mw; x++) {
      const i = ((y * step) * img.width + x * step) * 4;
      const r = img.data[i], g = img.data[i + 1], b = img.data[i + 2];
      const lum = (r + g + b) / 3;
      const sat = Math.max(r, g, b) - Math.min(r, g, b);
      mask[y * mw + x] = lum > 60 || sat > 45 ? 1 : 0;
    }
  }

  // Pass 1: rows that are mostly filled across the central width are card rows.
  const x0 = Math.floor(mw * 0.15), x1 = Math.floor(mw * 0.85);
  const rowFill = new Float32Array(mh);
  for (let y = 0; y < mh; y++) {
    let n = 0;
    for (let x = x0; x < x1; x++) n += mask[y * mw + x];
    rowFill[y] = n / (x1 - x0);
  }
  const candidateRows = new Uint8Array(mh);
  for (const [a, b] of findRuns(rowFill, 0.4, 4, 1)) for (let y = a; y <= b; y++) candidateRows[y] = 1;

  // Pass 2: columns that are mostly filled within those rows are card columns.
  const colFill = new Float32Array(mw);
  let rowsUsed = 0;
  for (let y = 0; y < mh; y++) if (candidateRows[y]) rowsUsed++;
  if (rowsUsed < 6) return [];
  for (let x = 0; x < mw; x++) {
    let n = 0;
    for (let y = 0; y < mh; y++) if (candidateRows[y]) n += mask[y * mw + x];
    colFill[x] = n / rowsUsed;
  }
  const colRuns = findRuns(colFill, 0.5, Math.max(4, Math.floor(mw * 0.04)), 1);
  if (colRuns.length < 2) return [];
  const colW = median(colRuns.map((r) => r[1] - r[0] + 1));
  const cols = colRuns.filter((r) => Math.abs(r[1] - r[0] + 1 - colW) <= colW * 0.15);
  if (cols.length < 2) return [];

  // Pass 3: card rows inside the card columns.
  const expectedH = colW / CARD_ASPECT;
  const rowFill2 = new Float32Array(mh);
  for (let y = 0; y < mh; y++) {
    let n = 0, total = 0;
    for (const [a, b] of cols) {
      for (let x = a; x <= b; x++) { n += mask[y * mw + x]; total++; }
    }
    rowFill2[y] = n / total;
  }
  const rows = findRuns(rowFill2, 0.5, Math.floor(expectedH * 0.5), 1)
    .filter((r) => {
      const h = r[1] - r[0] + 1;
      return h >= expectedH * 0.88 && h <= expectedH * 1.15;
    });

  const rects: Rect[] = [];
  for (const [ry0, ry1] of rows) {
    for (const [cx0, cx1] of cols) {
      rects.push({
        x: cx0 * step,
        y: ry0 * step,
        w: (cx1 - cx0 + 1) * step,
        h: (ry1 - ry0 + 1) * step,
      });
    }
  }
  return rects;
}

// ---------------------------------------------------------------------------
// Resampling
// ---------------------------------------------------------------------------

/** Area-averaged resample of a region to w x h. Colour is alpha weighted; alpha is averaged. */
export function resampleRegion(img: RawImage, rect: Rect, w: number, h: number): Float32Array {
  const out = new Float32Array(w * h * 4);
  for (let oy = 0; oy < h; oy++) {
    const sy0 = rect.y + (oy * rect.h) / h;
    const sy1 = rect.y + ((oy + 1) * rect.h) / h;
    for (let ox = 0; ox < w; ox++) {
      const sx0 = rect.x + (ox * rect.w) / w;
      const sx1 = rect.x + ((ox + 1) * rect.w) / w;
      let r = 0, g = 0, b = 0, a = 0, wsum = 0, n = 0;
      const iy0 = Math.max(0, Math.floor(sy0)), iy1 = Math.min(img.height - 1, Math.max(iy0, Math.ceil(sy1) - 1));
      const ix0 = Math.max(0, Math.floor(sx0)), ix1 = Math.min(img.width - 1, Math.max(ix0, Math.ceil(sx1) - 1));
      const stepY = Math.max(1, Math.floor((iy1 - iy0 + 1) / 4));
      const stepX = Math.max(1, Math.floor((ix1 - ix0 + 1) / 4));
      for (let y = iy0; y <= iy1; y += stepY) {
        for (let x = ix0; x <= ix1; x += stepX) {
          const i = (y * img.width + x) * 4;
          const al = img.data[i + 3] / 255;
          r += img.data[i] * al; g += img.data[i + 1] * al; b += img.data[i + 2] * al;
          wsum += al; a += al; n++;
        }
      }
      const o = (oy * w + ox) * 4;
      if (wsum > 0) { out[o] = r / wsum; out[o + 1] = g / wsum; out[o + 2] = b / wsum; }
      out[o + 3] = n ? a / n : 0;
    }
  }
  return out;
}

// ---------------------------------------------------------------------------
// Hero matching
// ---------------------------------------------------------------------------

/**
 * Where in the portrait the card crop sits. Calibrated on full resolution screenshots: the card shows
 * about 42% of the art width, centred, starting 7 to 9% from the top. A few small variations cover the rest.
 */
const WINDOW_SCALES = [0.39, 0.43, 0.47];
const WINDOW_SHIFTS = [-0.03, 0, 0.03];
const WINDOW_TOPS = [0.065, 0.08, 0.095];

/** Pixels that carry card overlays (badges, relic icon, new marker, level, diamonds) and are never compared. */
function overlayMask(): Uint8Array {
  const m = new Uint8Array(MATCH_W * MATCH_H);
  for (let y = 0; y < MATCH_H; y++) {
    for (let x = 0; x < MATCH_W; x++) {
      const fx = x / MATCH_W, fy = y / MATCH_H;
      const hidden = fx < 0.3 || fy > 0.76 || (fx > 0.64 && fy > 0.5) || (fx > 0.78 && fy < 0.16);
      m[y * MATCH_W + x] = hidden ? 0 : 1;
    }
  }
  return m;
}
const OVERLAY_OK = overlayMask();

export interface RefWindow {
  /** Indices (into the W x H grid) used for comparison. */
  idx: Int32Array;
  /** Zero-mean unit-norm channel vectors over idx: r, g, b. */
  ch: Float32Array[];
}

/** Builds the comparison windows for one hero from its transparent portrait. */
export function buildRefWindows(portrait: RawImage): RefWindow[] {
  const windows: RefWindow[] = [];
  for (const scale of WINDOW_SCALES) {
    const ww = portrait.width * scale;
    const hh = ww / CARD_ASPECT;
    for (const shift of WINDOW_SHIFTS) {
      const x0 = (portrait.width - ww) / 2 + shift * portrait.width;
      if (x0 < 0 || x0 + ww > portrait.width) continue;
      for (const top of WINDOW_TOPS) {
        const y0 = portrait.height * top;
        if (y0 + hh > portrait.height) continue;
        const px = resampleRegion(portrait, { x: x0, y: y0, w: ww, h: hh }, MATCH_W, MATCH_H);
        const idx: number[] = [];
        for (let i = 0; i < MATCH_W * MATCH_H; i++) {
          if (OVERLAY_OK[i] && px[i * 4 + 3] > 0.97) idx.push(i);
        }
        if (idx.length < 250) continue;
        windows.push({ idx: Int32Array.from(idx), ch: [0, 1, 2].map((c) => normalise(px, idx, c)) });
      }
    }
  }
  return windows;
}

function normalise(px: Float32Array, idx: number[], channel: number): Float32Array {
  const v = new Float32Array(idx.length);
  let mean = 0;
  for (let k = 0; k < idx.length; k++) { v[k] = px[idx[k] * 4 + channel]; mean += v[k]; }
  mean /= idx.length;
  let norm = 0;
  for (let k = 0; k < idx.length; k++) { v[k] -= mean; norm += v[k] * v[k]; }
  norm = Math.sqrt(norm) || 1;
  for (let k = 0; k < idx.length; k++) v[k] /= norm;
  return v;
}

/** Card pixels at matching resolution (RGB, 0..255). */
export function cardPixels(img: RawImage, rect: Rect): Float32Array {
  return resampleRegion(img, rect, MATCH_W, MATCH_H);
}

/** Best window score of one card against one hero. */
export function scoreCard(card: Float32Array, windows: RefWindow[]): number {
  let best = -1;
  for (const win of windows) {
    const n = win.idx.length;
    let sum = 0;
    for (let c = 0; c < 3; c++) {
      let mean = 0;
      for (let k = 0; k < n; k++) mean += card[win.idx[k] * 4 + c];
      mean /= n;
      let dot = 0, norm = 0;
      const ref = win.ch[c];
      for (let k = 0; k < n; k++) {
        const v = card[win.idx[k] * 4 + c] - mean;
        dot += v * ref[k];
        norm += v * v;
      }
      sum += dot / (Math.sqrt(norm) || 1);
    }
    const score = sum / 3;
    if (score > best) best = score;
  }
  return best;
}

export interface Candidate {
  id: string;
  score: number;
}

export type Confidence = "high" | "low";

export interface CardMatch {
  candidates: Candidate[];
  confidence: Confidence;
}

/**
 * Matches every card against every hero. Scores are centred per hero across the batch so heroes
 * with generic art (large smooth areas) do not win every uncertain card.
 */
export function matchCards(cards: Float32Array[], refs: Map<string, RefWindow[]>): CardMatch[] {
  const ids = [...refs.keys()];
  const raw: Float32Array[] = cards.map(() => new Float32Array(ids.length));
  cards.forEach((card, ci) => {
    ids.forEach((id, hi) => { raw[ci][hi] = scoreCard(card, refs.get(id)!); });
  });

  const centre = new Float32Array(ids.length);
  if (cards.length >= 12) {
    for (let hi = 0; hi < ids.length; hi++) {
      let mean = 0;
      for (let ci = 0; ci < cards.length; ci++) mean += raw[ci][hi];
      centre[hi] = (mean / cards.length) * 0.6;
    }
  }

  return cards.map((_, ci) => {
    const ranked = ids
      .map((id, hi) => ({ id, score: raw[ci][hi] - centre[hi] }))
      .sort((a, b) => b.score - a.score)
      .slice(0, 8);
    const margin = ranked[0].score - ranked[1].score;
    const confidence: Confidence = ranked[0].score >= 0.55 && margin >= 0.08 ? "high" : "low";
    return { candidates: ranked, confidence };
  });
}

// ---------------------------------------------------------------------------
// Tier (card background colour) and Divine rank
// ---------------------------------------------------------------------------

export type TierKey = "green" | "blue" | "teal" | "purple" | "gold" | "red" | "mythic" | "divine";

function rgbToHsv(r: number, g: number, b: number): [number, number, number] {
  r /= 255; g /= 255; b /= 255;
  const max = Math.max(r, g, b), min = Math.min(r, g, b), d = max - min;
  let h = 0;
  if (d > 0) {
    if (max === r) h = ((g - b) / d + 6) % 6;
    else if (max === g) h = (b - r) / d + 2;
    else h = (r - g) / d + 4;
  }
  return [h * 60, max === 0 ? 0 : d / max, max];
}

const inRange = (h: number, a: number, b: number) => (a <= b ? h >= a && h <= b : h >= a || h <= b);

export interface TierGuess {
  tier: TierKey;
  /** 0..1, share of frame pixels that look like the winning tier. */
  share: number;
  /** Divine rank (number of diamonds); 0 for other tiers. */
  divineRank: number;
}

function tierOfPixel(h: number, s: number, v: number): TierKey | null {
  if (inRange(h, 230, 292) && s >= 0.1 && s < 0.36 && v >= 0.6) return "divine";
  if (inRange(h, 188, 226) && s >= 0.08 && s < 0.32 && v >= 0.58) return "mythic";
  if (inRange(h, 138, 196) && s >= 0.2 && v >= 0.42) return "teal";
  if (inRange(h, 18, 56) && s >= 0.3) return "gold";
  if (inRange(h, 335, 18) && s >= 0.28) return "red";
  if (inRange(h, 262, 325) && s >= 0.3 && v < 0.6) return "purple";
  if (inRange(h, 200, 252) && s >= 0.12 && v < 0.45) return "blue";
  if (inRange(h, 88, 140) && s >= 0.15 && v < 0.45) return "green";
  return null;
}

/**
 * Classifies a card by the colour of its frame (outer band on top, left and right), where the hero art
 * hardly reaches. The tier is the colour family with the largest share of frame pixels.
 */
export function classifyTier(img: RawImage, rect: Rect): TierGuess {
  const W = 48, H = 64;
  const px = resampleRegion(img, rect, W, H);
  const votes: Record<TierKey, number> = { green: 0, blue: 0, teal: 0, purple: 0, gold: 0, red: 0, mythic: 0, divine: 0 };
  let total = 0;
  for (let y = 0; y < H; y++) {
    for (let x = 0; x < W; x++) {
      const onBand = y <= 2 || x <= 1 || x >= W - 3;
      if (!onBand || (x < 14 && y < 18)) continue; // skip the faction badge corner
      const o = (y * W + x) * 4;
      const [h, s, v] = rgbToHsv(px[o], px[o + 1], px[o + 2]);
      total++;
      const tier = tierOfPixel(h, s, v);
      if (tier) votes[tier]++;
    }
  }
  let best: TierKey = "gold";
  let bestShare = 0;
  for (const key of Object.keys(votes) as TierKey[]) {
    const share = total ? votes[key] / total : 0;
    if (share > bestShare) { best = key; bestShare = share; }
  }
  return { tier: best, share: bestShare, divineRank: best === "divine" ? countDiamonds(img, rect) : 0 };
}

/**
 * True when the card carries the gold sun element at the top left, which marks the "+" step of a tier
 * (Elite+, Exalted+). Measured on the area right of the faction badge.
 */
export function hasGoldElement(img: RawImage, rect: Rect): boolean {
  const W = 40, H = 30;
  const px = resampleRegion(img, { x: rect.x + rect.w * 0.22, y: rect.y, w: rect.w * 0.38, h: rect.h * 0.22 }, W, H);
  let gold = 0;
  for (let i = 0; i < W * H; i++) {
    const [h, s, v] = rgbToHsv(px[i * 4], px[i * 4 + 1], px[i * 4 + 2]);
    if (h >= 32 && h <= 58 && s >= 0.4 && v >= 0.55) gold++;
  }
  return gold / (W * H) >= 0.12;
}

/**
 * Counts the white diamond gems in the dark band at the bottom left of a Divine card (Divine 0 to 5).
 * The gems sit in fixed slots, about 10% of the card width apart, and fill from the left without gaps.
 * A slot counts when its centre is white and the area below it is dark, which rules out bright holographic facets.
 */
export function countDiamonds(img: RawImage, rect: Rect): number {
  const SLOT_X0 = 0.11, SLOT_STEP = 0.1, GEM_Y = 0.9;
  let count = 0;
  for (let k = 0; k < 5; k++) {
    const cx = rect.x + rect.w * (SLOT_X0 + SLOT_STEP * k);
    const cy = rect.y + rect.h * GEM_Y;
    const centre = brightness(img, { x: cx - rect.w * 0.02, y: cy - rect.h * 0.02, w: rect.w * 0.04, h: rect.h * 0.04 });
    if (centre < 175) break;
    // A gem sits on the dark band, so the area just below it is dark; bright art or hologram is not.
    const below = brightness(img, { x: cx - rect.w * 0.02, y: cy + rect.h * 0.045, w: rect.w * 0.04, h: rect.h * 0.03 });
    if (below > 125) break;
    count++;
  }
  return count;
}

/** Mean of the darkest channel in a box: high only for near-white areas. */
function brightness(img: RawImage, box: Rect): number {
  const px = resampleRegion(img, box, 10, 10);
  let sum = 0;
  for (let i = 0; i < 100; i++) sum += Math.min(px[i * 4], px[i * 4 + 1], px[i * 4 + 2]);
  return sum / 100;
}

// ---------------------------------------------------------------------------
// Relic icon (shield at the right of the card; its inner glyph changes with the relic level)
// ---------------------------------------------------------------------------

/** 0 = no relic. The glyph steps at 1, 10, 20 and 30; levels in between show the glyph of the step below. */
export type RelicLevel = 0 | 1 | 10 | 20 | 30;

/** Region of the card that holds the relic shield (fractions of the card), resampled to 48 x 64. */
const RELIC_REGION = { x: 0.64, y: 0.48, w: 0.32, h: 0.32 };
const RW = 48, RH = 64;
/** Only the inside of the shield is compared: columns RC0..RC1, rows RR0..RR1 of the 48 x 64 grid. */
export const RELIC_COLS: [number, number] = [11, 38];
export const RELIC_ROWS: [number, number] = [6, 52];
export const RELIC_MASK_LEN = (RELIC_COLS[1] - RELIC_COLS[0]) * (RELIC_ROWS[1] - RELIC_ROWS[0]);

/** The shield does not sit on exactly the same pixel on every card, so a few shifted masks are compared. */
const RELIC_SHIFTS: [number, number][] = [];
for (const dy of [-0.02, 0, 0.02]) for (const dx of [-0.02, 0, 0.02]) RELIC_SHIFTS.push([dx, dy]);

/** Bright (white-blue) glyph pixels inside the shield, as 0/1. The gold frame and the dark blue ground are ignored. */
export function relicMask(img: RawImage, rect: Rect, dx = 0, dy = 0): Uint8Array {
  const region: Rect = {
    x: rect.x + rect.w * (RELIC_REGION.x + dx), y: rect.y + rect.h * (RELIC_REGION.y + dy),
    w: rect.w * RELIC_REGION.w, h: rect.h * RELIC_REGION.h,
  };
  const px = resampleRegion(img, region, RW, RH);
  const out = new Uint8Array(RELIC_MASK_LEN);
  const cols = RELIC_COLS[1] - RELIC_COLS[0];
  for (let y = RELIC_ROWS[0]; y < RELIC_ROWS[1]; y++) {
    for (let x = RELIC_COLS[0]; x < RELIC_COLS[1]; x++) {
      const o = (y * RW + x) * 4;
      const r = px[o], g = px[o + 1], b = px[o + 2];
      const max = Math.max(r, g, b), min = Math.min(r, g, b);
      const sat = (max - min) / (max + 1e-6);
      if (b >= r - 5 && b > 150 && sat < 0.5 && max > 170) out[(y - RELIC_ROWS[0]) * cols + (x - RELIC_COLS[0])] = 1;
    }
  }
  return out;
}

export function relicMasks(img: RawImage, rect: Rect): Uint8Array[] {
  return RELIC_SHIFTS.map(([dx, dy]) => relicMask(img, rect, dx, dy));
}

function iou(a: Uint8Array, b: Uint8Array): number {
  let inter = 0, union = 0;
  for (let i = 0; i < a.length; i++) {
    if (a[i] & b[i]) inter++;
    if (a[i] | b[i]) union++;
  }
  return union ? inter / union : 0;
}

export interface RelicGuess {
  level: RelicLevel;
  /** Overlap with the best template (0..1). */
  score: number;
  /** Gap to the second best level; small means the icon is ambiguous. */
  margin: number;
}

/** Hex string (one nibble per 4 mask cells) -> mask. */
export function unpackMask(hex: string): Uint8Array {
  const out = new Uint8Array(RELIC_MASK_LEN);
  for (let i = 0; i < RELIC_MASK_LEN; i++) {
    const nibble = parseInt(hex[i >> 2], 16);
    out[i] = (nibble >> (3 - (i & 3))) & 1;
  }
  return out;
}

export function packMask(mask: Uint8Array): string {
  let hex = "";
  for (let i = 0; i < mask.length; i += 4) {
    hex += (((mask[i] << 3) | ((mask[i + 1] ?? 0) << 2) | ((mask[i + 2] ?? 0) << 1) | (mask[i + 3] ?? 0))).toString(16);
  }
  return hex;
}

/** Share of dark blue shield filling inside the shield region; empty card art has almost none. */
export function relicShieldShare(img: RawImage, rect: Rect): number {
  const region: Rect = {
    x: rect.x + rect.w * RELIC_REGION.x, y: rect.y + rect.h * RELIC_REGION.y,
    w: rect.w * RELIC_REGION.w, h: rect.h * RELIC_REGION.h,
  };
  const px = resampleRegion(img, region, RW, RH);
  let navy = 0, total = 0;
  for (let y = RELIC_ROWS[0]; y < RELIC_ROWS[1]; y++) {
    for (let x = RELIC_COLS[0]; x < RELIC_COLS[1]; x++) {
      const o = (y * RW + x) * 4;
      const r = px[o], g = px[o + 1], b = px[o + 2];
      total++;
      if (b > r + 30 && b > g + 15 && b > 60 && b < 190 && r < 110) navy++;
    }
  }
  return navy / total;
}

/** Classifies the relic icon by overlap with labelled glyph templates. */
export function classifyRelic(img: RawImage, rect: Rect, templates: Record<string, string[]>): RelicGuess {
  if (relicShieldShare(img, rect) < 0.06) return { level: 0, score: 1, margin: 1 };
  const masks = relicMasks(img, rect);
  const best: [RelicLevel, number][] = [];
  for (const [level, list] of Object.entries(templates)) {
    let top = 0;
    for (const hex of list) {
      const tpl = unpackMask(hex);
      for (const m of masks) top = Math.max(top, iou(m, tpl));
    }
    best.push([Number(level) as RelicLevel, top]);
  }
  best.sort((a, b) => b[1] - a[1]);
  return { level: best[0][0], score: best[0][1], margin: best[0][1] - (best[1]?.[1] ?? 0) };
}
