// Builds the guide data for one hero from the hero JSON and the knowledge snapshot.
// Pure and deterministic: the same inputs give the same output. No language model is involved;
// every statement is the declared text unchanged or a fixed sentence over the store's counts.
// Rules: docs/audits/hero-guide-system.md (sections 4 to 6). Check the result with validateGuide.mjs.
import { createHash } from "node:crypto";
import { interpretHero } from "./interpret.mjs";
import { buildVerdict } from "./verdict.mjs";

const OBSERVED = new Set(["observed", "supported", "contradicted"]);
const NOT_CITABLE = new Set(["unknown", "outdated"]);

const humanize = (text) => String(text || "").replace(/_/g, " ");
const hashOf = (value) => createHash("sha256").update(JSON.stringify(value)).digest("hex").slice(0, 16);
const heroFile = (hero) => `src/data/heroes/${hero.id}.json`;

function withHash(statement) {
  const { id, text, claims, dependsOn, scope, sample } = statement;
  return { ...statement, hash: hashOf({ id, text, claims, dependsOn, scope, sample }) };
}

function declaredClaim(snapshot, hero, skill) {
  const prefix = `${hero.id}.${skill.id}@`;
  const key = Object.keys(snapshot.claims || {}).find((k) => k.startsWith(prefix));
  const claim = key && snapshot.claims[key];
  return claim && claim.type === "declared" && !NOT_CITABLE.has(claim.status) ? key : null;
}

function skillStatements(hero, snapshot) {
  const mechanics = [];
  const progression = [];
  hero.skills.forEach((skill, index) => {
    const base = `${heroFile(hero)}#skills[${index}]`;
    const claim = declaredClaim(snapshot, hero, skill);
    mechanics.push({
      id: `${hero.id}.${skill.id}`, title: skill.name,
      statements: [withHash({
        id: `${hero.id}.${skill.id}.text`, section: "mechanics", kind: "declared", evidence: "confirmed",
        text: skill.description, claims: claim ? [claim] : [], dependsOn: [`${base}.description`],
      })],
    });
    for (const [level, text] of Object.entries(skill.upgrades || {})) {
      progression.push(withHash({
        id: `${hero.id}.${skill.id}.${level}`, section: "progression", kind: "declared", evidence: "confirmed",
        label: `${skill.name}, ${level.replace(/^level/, "level ")}`,
        text, claims: [], dependsOn: [`${base}.upgrades.${level}`],
      }));
    }
  });
  return { mechanics, progression };
}

function relicStatements(hero) {
  const relic = hero.relic;
  if (!relic?.description) return [];
  const base = `${heroFile(hero)}#relic`;
  const list = [withHash({
    id: `${hero.id}.relic.base`, section: "dependencies.amplifying", kind: "declared", evidence: "confirmed",
    label: `Relic: ${relic.name}`, text: relic.description, claims: [], dependsOn: [`${base}.description`],
  })];
  for (const [level, text] of Object.entries(relic.upgrades || {})) {
    list.push(withHash({
      id: `${hero.id}.relic.${level}`, section: "dependencies.amplifying", kind: "declared", evidence: "confirmed",
      label: `Relic: ${relic.name}, ${level.replace(/^level/, "level ")}`,
      text, claims: [], dependsOn: [`${base}.upgrades.${level}`],
    }));
  }
  return list;
}

function overviewStatement(hero) {
  const parts = [["Faction", "faction"], ["Role", "role"], ["Class", "class"]].filter(([, key]) => hero[key]);
  if (!parts.length) return [];
  return [withHash({
    id: `${hero.id}.overview.identity`, section: "overview", kind: "declared", evidence: "confirmed",
    text: parts.map(([label, key]) => `${label}: ${hero[key]}.`).join(" "),
    facts: parts.map(([label, key]) => ({ label, value: hero[key] })),
    claims: [], dependsOn: parts.map(([, key]) => `${heroFile(hero)}#${key}`),
  })];
}

function ruleStatement(id, claim) {
  const ev = claim.evidence;
  const modes = Object.keys(claim.coverage?.mode || {}).filter((m) => m !== "unknown").sort();
  const builds = claim.scope?.client_build || [];
  if (!modes.length) return null;
  const summary = claim.summary || `Observed behavior of ${humanize(claim.mechanic)}.`;
  const contradicted = claim.status === "contradicted";
  const matched = `${ev.confirmed} of ${ev.eligible} eligible cases matched`;
  const text = contradicted
    ? `Checked: ${summary} Observed: ${matched}, ${ev.failed} deviated, across ${ev.independent_battles} independent battles; cause not established.`
    : `Checked: ${summary} Observed: ${matched}, across ${ev.independent_battles} independent battles.`;
  return withHash({
    id, section: "behavior", kind: "observed", evidence: "observed", text, claims: [id], dependsOn: [],
    scope: { mode: modes, ...(builds.length ? { client_build: builds } : {}) },
    sample: { eligible: ev.eligible, battles: ev.independent_battles, confirmed: ev.confirmed },
    limitations: claim.limitations || [],
    ...(claim.observedValue ? { observed: claim.observedValue } : {}),
    ...(contradicted ? { deviation: { failed: ev.failed, eligible: ev.eligible } } : {}),
  });
}

function behaviorAndGaps(hero, snapshot) {
  const behavior = [];
  const gaps = [];
  const own = Object.entries(snapshot.claims || {}).filter(([, c]) => c.hero === hero.id);
  const ruleMechanics = new Set(own.filter(([, c]) => c.type === "rule").map(([, c]) => c.mechanic));
  for (const [id, claim] of own) {
    if (claim.type === "rule") {
      const ev = claim.evidence || {};
      const summary = claim.summary || `Observed behavior of ${humanize(claim.mechanic)}.`;
      if (OBSERVED.has(claim.status)) {
        const statement = ruleStatement(id, claim);
        if (statement) behavior.push({ id, title: humanize(claim.mechanic), statements: [statement] });
        else gaps.push({ id: `${id}.gap`, text: `${summary} The mode of the recorded fights is unknown, so it is not stated.`, claims: [id] });
        if (ev.ambiguous > 0) gaps.push({ id: `${id}.ambiguous`, text: `${ev.ambiguous} further cases of this check could not be classified.`, claims: [id] });
      } else if (claim.status === "unknown") {
        const open = ev.ambiguous > 0 ? ` ${ev.ambiguous} cases could not be classified.` : "";
        gaps.push({ id: `${id}.gap`, text: `Not yet concluded: ${summary}${open}`, claims: [id] });
      }
    } else if (claim.type === "hypothesis" && claim.status !== "outdated" && !ruleMechanics.has(claim.mechanic)) {
      gaps.push({ id: `${id}.gap`, text: `Not yet tested: ${humanize(claim.mechanic)}.`, claims: [id] });
    }
  }
  return { behavior, gaps };
}

export function generateGuide({ hero, snapshot, date, effects = null, heroes = [], ratings = null }) {
  const verdict = ratings ? buildVerdict(ratings) : null;
  const { mechanics, progression } = skillStatements(hero, snapshot);
  const { behavior, gaps } = behaviorAndGaps(hero, snapshot);
  const overview = { mechanicTags: [...(hero.synergies || [])], statements: overviewStatement(hero) };
  const dependencies = { mandatory: [], enabling: [], amplifying: relicStatements(hero), limiting: [] };

  const hasDeclaredClaim = mechanics.some((m) => m.statements.some((s) => s.claims.length));
  const maturity = behavior.length ? "combat" : hasDeclaredClaim ? "mechanical" : "static";

  const sections = { overview, mechanics, behavior, dependencies, progression, gaps };
  const sectionHashes = Object.fromEntries(Object.entries(sections).map(([k, v]) => [k, hashOf(v)]));
  return {
    heroId: hero.id, guideVersion: 1,
    knowledge: { snapshotVersion: snapshot.version ?? null, analysisVersion: 1 },
    maturity, overview, mechanics, abilityLinks: [], behavior, dependencies, progression, gaps, takeaways: [],
    ...(verdict ? { verdict } : {}),
    ...(effects ? { interpretation: interpretHero({ hero, effects, snapshot, heroes }) } : {}),
    meta: { generatedAt: date, sectionHashes },
  };
}
