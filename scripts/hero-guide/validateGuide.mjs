// Validates a generated hero guide against the hero data and a snapshot of the knowledge store.
// Rules: docs/audits/hero-guide-system.md (sections 4 to 6). Pure functions, no file access.

const KINDS = new Set(["declared", "derived", "observed", "conditional"]);
const EVIDENCE_RANK = { untested: 0, observed: 1, confirmed: 2 };
const MATURITY = new Set(["static", "mechanical", "combat"]);
const NOT_PUBLISHABLE = new Set(["unknown", "outdated"]);
const OBSERVED_STATUS = new Set(["observed", "supported", "contradicted"]);

import { validateEffects } from "./interpret.mjs";
import { buildVerdict } from "./verdict.mjs";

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

export function validateGuide(guide, { hero, snapshot, effects = null, ratings = null }) {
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

  if (guide.interpretation) {
    if (!effects) fail("INTERPRETATION_NO_EFFECTS", guide.heroId, "an interpretation needs its effects file");
    else for (const message of validateInterpretation(guide.interpretation, { hero, snapshot, effects })) fail("INTERPRETATION", guide.heroId, message);
  }

  const empty = { overview: guide.overview?.statements, mechanics: guide.mechanics, behavior: guide.behavior, progression: guide.progression, takeaways: guide.takeaways };
  for (const [name, list] of Object.entries(empty)) if (!list?.length) warnings.push({ code: "EMPTY_SECTION", id: name, message: `${name} is empty and is not rendered` });
  // The verdict is copied from the central rating data; it must match that data exactly.
  if (ratings) {
    const expected = buildVerdict(ratings);
    if (JSON.stringify(guide.verdict ?? null) !== JSON.stringify(expected)) fail("VERDICT_MISMATCH", "verdict", "verdict differs from src/data/ratings; regenerate the guide");
  }
  return { errors, warnings };
}

const INTERPRETATION_CLASSES = new Set(["fact", "consequence", "implication", "potential", "observed", "open"]);

/** An interpretation may connect facts, but it must cite its atoms, stay inside the numbers it can show and never judge. */
export function validateInterpretation(interpretation, { hero, snapshot, effects }) {
  const problems = [...validateEffects(effects, hero)];
  const atomIds = new Set(effects.atoms.map((a) => a.id));
  const allowed = new Set([...numbers(JSON.stringify([hero.skills, hero.relic])), ...numericLeaves(effects)]);
  for (const s of interpretation.statements || []) {
    const where = `statement ${s.id}`;
    if (!INTERPRETATION_CLASSES.has(s.class)) problems.push(`${where}: unknown class ${s.class}`);
    if (!(s.basis || []).length || s.basis.some((b) => !atomIds.has(b))) problems.push(`${where}: basis must name effect atoms`);
    if (JUDGEMENT.test(s.text)) problems.push(`${where}: judgement wording`);
    for (const id of s.claims || []) {
      const claim = snapshot?.claims?.[id];
      if (!claim) problems.push(`${where}: claim ${id} is not in the snapshot`);
      else if (NOT_PUBLISHABLE.has(claim.status)) problems.push(`${where}: claim ${id} is ${claim.status}`);
    }
    if (s.class === "observed" && !(s.claims || []).length) problems.push(`${where}: observed needs a claim`);
    const own = new Set([...allowed, ...numericLeaves(s.evidence), ...(s.calc || []).map((c) => String(c.result)),
      ...(s.claims || []).flatMap((id) => [...numericLeaves(snapshot?.claims?.[id]?.evidence), ...numericLeaves(snapshot?.claims?.[id]?.observedValue)])]);
    for (const n of numbers(s.text)) if (!own.has(n)) problems.push(`${where}: number ${n} is neither in the hero text, the effects, a calculation nor the evidence`);
  }
  problems.push(...validateEditorial(interpretation, { hero, effects, allowed }));
  return problems;
}

// Phrases that would fit almost any hero. They carry no information and are rejected.
const GENERIC_PHRASES = [
  /benefits? from healing/i, /needs? sufficient survival/i, /works? well with (?:supportive|other|most) heroes/i,
  /becomes? stronger through progression/i, /can protect the team/i, /benefits? from energy generation/i,
  /needs? to survive/i, /scales? with (?:level|investment)/i,
];
const tokens = (text) => new Set(String(text).toLowerCase().replace(/[^a-z0-9 ]+/g, " ").split(/\s+/).filter((w) => w.length > 3));
const similarity = (a, b) => {
  const x = tokens(a), y = tokens(b);
  if (!x.size || !y.size) return 0;
  let shared = 0;
  for (const w of x) if (y.has(w)) shared++;
  return shared / Math.min(x.size, y.size);
};

/** Editorial text must be specific (hero substitution test), free of generic filler, not repeated across sections, and inside the numbers it may use. */
export function validateEditorial(ip, { hero, effects, allowed }) {
  const problems = [];
  if (!ip.editorial) return problems;
  const atomIds = new Set(effects.atoms.map((a) => a.id));
  const anchors = [...(ip.lanes || []).map((l) => l.name), ...Object.values(effects.needs || {}).map((n) => n.name)].map((n) => n.toLowerCase());
  const items = [];
  const add = (section, text, basis) => items.push({ section, text, basis });
  add("intro", ip.editorial.intro, ip.editorial.basis);
  add("contribution", ip.editorial.contribution, ip.editorial.basis);
  add("title title", ip.editorial.title, ip.editorial.basis);
  add("tagline", ip.editorial.tagline, ip.editorial.basis);
  for (const h of ip.editorial.highlights || []) {
    add(`highlight ${h.label}`, `${h.big} ${h.label}. ${h.text} ${h.when}`, h.basis);
    if (!allowed.has(String(h.big).match(/\d+(?:\.\d+)?/)?.[0])) problems.push(`editorial highlight ${h.label}: ${h.big} is not in the hero text or the effects`);
  }
  const ex = ip.explorer;
  if (ex) {
    const ids = new Set(ex.effects.map((e) => e.id));
    const lanes = new Set(ex.effects.map((e) => e.lane));
    add("explorer lead", ex.lead, [...ids]);
    for (const c of ex.casts) if (!lanes.has(c.lane)) problems.push(`editorial explorer: cast lane ${c.lane} has no effects`);
    for (const c of ex.conditions) {
      add(`explorer condition ${c.id}`, c.label, c.atoms);
      for (const id of c.atoms) if (!ids.has(id)) problems.push(`editorial explorer: condition ${c.id} names unknown effect ${id}`);
    }
    for (const n of ex.needs) add(`explorer need ${n.id}`, n.label, [...ids]);
    for (const t of ex.targets) add(`explorer target ${t.id}`, t.label, [...ids]);
    for (const e of ex.effects) {
      if (e.onlyTarget && !ex.targets.some((t) => t.id === e.onlyTarget)) problems.push(`editorial explorer: ${e.id} names unknown target ${e.onlyTarget}`);
      if (e.requiresPrior && !e.priorNote) problems.push(`editorial explorer: ${e.id} needs a priorNote`);
      if (e.priorNote) add(`explorer note ${e.id}`, e.priorNote, [e.id]);
      if (e.assumption) add(`explorer assumption ${e.id}`, e.assumption, [e.id]);
    }
  }
  const RELATIONS = new Set(["complementary", "alternative", "shared", "redundant", "conflict", "validated"]);
  for (const t of ip.team || []) if (!RELATIONS.has(t.relation)) problems.push(`editorial team ${t.id}: unknown relation ${t.relation}`);
  for (const i of ip.editorial.insights || []) { add(`insight ${i.title}`, i.text, i.basis); add(`insight title ${i.title}`, i.title, i.basis); }
  for (const st of ip.story || []) {
    add(`story ${st.id}`, st.lead, [...st.together, ...st.conditional].map((x) => x.atom));
    for (const c of st.conditional) add(`story ${st.id} condition`, c.if, [c.atom]);
  }
  for (const t of ip.team || []) add(`team ${t.id}`, t.why, t.basis);
  for (const at of effects.atoms) if (at.matters) add(`matters ${at.id}`, at.matters, [at.id]);
  for (const it of items) {
    const where = `editorial ${it.section}`;
    if (!it.text) { problems.push(`${where}: empty`); continue; }
    if (!(it.basis || []).length || it.basis.some((b) => !atomIds.has(b))) problems.push(`${where}: basis must name effect atoms`);
    if (JUDGEMENT.test(it.text)) problems.push(`${where}: judgement wording`);
    for (const re of GENERIC_PHRASES) if (re.test(it.text)) problems.push(`${where}: generic phrase ${re}`);
    for (const n of numbers(it.text)) if (!allowed.has(n)) problems.push(`${where}: number ${n} is not in the hero text or the effects`);
    const lower = it.text.toLowerCase();
    const specific = anchors.some((a) => lower.includes(a)) || /\d/.test(it.text);
    if (!specific && !it.section.startsWith("story") && !it.section.startsWith("insight title") && !it.section.startsWith("title") && !it.section.startsWith("explorer") && !it.section.startsWith("highlight")) problems.push(`${where}: names no skill, mechanic or number (fails the hero substitution test)`);
  }
  // Redundancy: the long statements of different sections must not say the same thing.
  const long = items.filter((i) => i.text && i.text.length > 60 && !i.section.includes("condition") && !i.section.startsWith("matters"));
  for (let i = 0; i < long.length; i++) for (let j = i + 1; j < long.length; j++) {
    if (long[i].section.split(" ")[0] === long[j].section.split(" ")[0] && long[i].section.startsWith("team")) continue;
    if (similarity(long[i].text, long[j].text) > 0.8) problems.push(`editorial: "${long[i].section}" and "${long[j].section}" repeat each other`);
  }
  return problems;
}
