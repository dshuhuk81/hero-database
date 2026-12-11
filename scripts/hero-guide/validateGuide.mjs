// Validates a generated hero guide against the hero data and a snapshot of the knowledge store.
// Rules: docs/audits/hero-guide-system.md (sections 4 to 6). Pure functions, no file access.

const KINDS = new Set(["declared", "derived", "observed", "conditional"]);
const EVIDENCE_RANK = { untested: 0, observed: 1, confirmed: 2 };
const MATURITY = new Set(["static", "mechanical", "combat"]);
const NOT_PUBLISHABLE = new Set(["unknown", "outdated"]);
const OBSERVED_STATUS = new Set(["observed", "supported", "contradicted"]);

// Rankings, superlatives and verdicts on a cause that is not established.
const JUDGEMENT = /\b(best|worst|must[- ]?have|top[- ]tier|[sabcd][- ]tier|tier [sabcd]|meta|overpowered|perfect(?:ly)?|excellent|extremely|incredibly|amazing|wrong|incorrect|broken|bugged|false)\b/i;

const numbers = (text) => (String(text).match(/\d+(?:\.\d+)?/g) || []);

function numericLeaves(value, out = new Set()) {
  if (typeof value === "number") out.add(String(value));
  else if (value && typeof value === "object") for (const v of Object.values(value)) numericLeaves(v, out);
  return out;
}

/** Resolves "src/data/heroes/<id>.json#skills[0].upgrades" inside the hero object. */
function resolvePath(hero, path) {
  const [file, rest = ""] = String(path).split("#");
  if (file !== `src/data/heroes/${hero.id}.json`) return undefined;
  let node = hero;
  for (const token of rest.split(/[.\[\]]/).filter(Boolean)) {
    if (node == null || typeof node !== "object") return undefined;
    node = node[token];
  }
  return node;
}

function regularStatements(guide) {
  const out = [];
  const push = (list, where) => (list || []).forEach((s) => out.push({ s, where }));
  push(guide.overview?.statements, "overview");
  for (const group of ["mechanics", "behavior"]) {
    for (const item of guide[group] || []) push(item.statements, group);
  }
  for (const key of ["mandatory", "enabling", "amplifying", "limiting"]) push(guide.dependencies?.[key], `dependencies.${key}`);
  push(guide.progression, "progression");
  return out;
}

export function validateGuide(guide, { hero, snapshot }) {
  const errors = [];
  const warnings = [];
  const fail = (code, id, message) => errors.push({ code, id, message });
  const claims = snapshot?.claims || {};

  if (guide.heroId !== hero.id) fail("WRONG_HERO", guide.heroId, `guide is for ${guide.heroId}, hero data is ${hero.id}`);
  if (!MATURITY.has(guide.maturity)) fail("BAD_SHAPE", "guide", `maturity must be one of ${[...MATURITY].join(", ")}`);

  const regular = regularStatements(guide);
  const takeaways = guide.takeaways || [];
  const ids = new Map();
  for (const { s } of [...regular, ...takeaways.map((s) => ({ s }))]) {
    if (ids.has(s.id)) fail("DUPLICATE_ID", s.id, "statement id used twice");
    ids.set(s.id, s);
  }

  for (const { s } of regular) {
    const id = s.id;
    if (typeof s.text !== "string" || !s.text || !KINDS.has(s.kind) || !(s.evidence in EVIDENCE_RANK || s.evidence === "validated")) {
      fail("BAD_SHAPE", id, "statement needs text, a known kind and an evidence level");
      continue;
    }
    const ruleClaims = [];
    const allowed = new Set();
    const sources = (s.claims?.length || 0) + (s.dependsOn?.length || 0);
    if (!sources) fail("NO_SOURCE", id, "statement cites no claim and no hero data path");
    for (const claimId of s.claims || []) {
      const claim = claims[claimId];
      if (!claim) { fail("UNKNOWN_CLAIM", id, `claim ${claimId} is not in the knowledge snapshot`); continue; }
      if (NOT_PUBLISHABLE.has(claim.status)) fail("CLAIM_NOT_PUBLISHABLE", id, `claim ${claimId} is ${claim.status}`);
      if (claim.type === "rule") ruleClaims.push([claimId, claim]);
      numericLeaves(claim.evidence).forEach((n) => allowed.add(n));
    }
    for (const path of s.dependsOn || []) {
      const node = resolvePath(hero, path);
      if (node === undefined) { fail("BAD_PATH", id, `${path} does not resolve in the hero data`); continue; }
      numbers(JSON.stringify(node)).forEach((n) => allowed.add(n));
    }

    // Evidence level cannot exceed what the sources support.
    const onlyDeclared = ruleClaims.length === 0;
    const observedOk = ruleClaims.some(([, c]) => OBSERVED_STATUS.has(c.status));
    if (s.evidence === "validated") fail("OVERSTATED", id, "the store never assigns validated");
    else if (s.evidence === "confirmed" && (!onlyDeclared || s.kind !== "declared")) fail("OVERSTATED", id, "confirmed needs a declared source only");
    else if (s.evidence === "observed" && !observedOk) fail("OVERSTATED", id, "observed needs a rule claim with observed, supported or contradicted status");

    if (s.evidence === "observed" && ruleClaims.length) {
      const scoped = Object.values(s.scope || {}).some((v) => Array.isArray(v) && v.length);
      if (!scoped) fail("OBSERVED_NEEDS_SCOPE", id, "observed statements name the mode or build they hold for");
      const [, claim] = ruleClaims[0];
      const ev = claim.evidence || {};
      if (JSON.stringify(s.observed ?? null) !== JSON.stringify(claim.observedValue ?? null)) {
        fail("OBSERVED_MISMATCH", id, "observed values must equal the store");
      }
      if (s.sample?.eligible !== ev.eligible || s.sample?.battles !== ev.independent_battles
          || (s.sample?.confirmed !== undefined && s.sample.confirmed !== ev.confirmed)) {
        fail("SAMPLE_MISMATCH", id, `sample must equal the store (${ev.eligible} cases, ${ev.independent_battles} battles)`);
      }
    }
    const required = ruleClaims.flatMap(([, c]) => c.limitations || []);
    for (const limit of required) {
      if (!(s.limitations || []).includes(limit)) fail("LIMITATION_DROPPED", id, `limitation not carried: ${limit}`);
    }
    for (const [claimId, claim] of ruleClaims) {
      if (claim.status !== "contradicted") continue;
      if (!s.deviation) fail("DEVIATION_MISSING", id, `claim ${claimId} is contradicted: state the deviation neutrally`);
      else if (s.deviation.failed !== claim.evidence.failed || s.deviation.eligible !== claim.evidence.eligible) {
        fail("DEVIATION_MISMATCH", id, "deviation counts must equal the store");
      }
    }
    for (const n of numbers(s.text)) {
      if (!allowed.has(n)) fail("NUMBER_NOT_IN_SOURCE", id, `number ${n} is not in the cited sources`);
    }
    if (JUDGEMENT.test(s.text)) fail("JUDGEMENT_WORD", id, "ranking, superlative or verdict wording");
  }

  for (const t of takeaways) {
    const origins = (t.derivedFrom || []).map((origin) => regular.find(({ s }) => s.id === origin)?.s);
    if (!origins.length || origins.some((o) => !o)) { fail("TAKEAWAY_NO_ORIGIN", t.id, "takeaways derive from existing statements"); continue; }
    const ceiling = Math.min(...origins.map((o) => EVIDENCE_RANK[o.evidence] ?? 0));
    if ((EVIDENCE_RANK[t.evidence] ?? 99) > ceiling) fail("OVERSTATED", t.id, "takeaway is stronger than its origins");
    const allowed = new Set(origins.flatMap((o) => numbers(o.text)));
    for (const n of numbers(t.text)) if (!allowed.has(n)) fail("NUMBER_NOT_IN_SOURCE", t.id, `number ${n} is not in the origin statements`);
    if (JUDGEMENT.test(t.text)) fail("JUDGEMENT_WORD", t.id, "ranking, superlative or verdict wording");
  }

  for (const link of guide.abilityLinks || []) {
    if (!regular.some(({ s }) => s.id === link.statement)) fail("LINK_WITHOUT_STATEMENT", link.statement, "diagram link needs a statement in the guide");
  }

  const empty = { overview: guide.overview?.statements, mechanics: guide.mechanics, behavior: guide.behavior, progression: guide.progression, takeaways: guide.takeaways };
  for (const [name, list] of Object.entries(empty)) if (!list?.length) warnings.push({ code: "EMPTY_SECTION", id: name, message: `${name} is empty and is not rendered` });
  return { errors, warnings };
}
