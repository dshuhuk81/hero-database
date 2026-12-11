import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { validateGuide } from "../scripts/hero-guide/validateGuide.mjs";

const hero = JSON.parse(readFileSync(new URL("../src/data/heroes/heket.json", import.meta.url), "utf8"));

const LIMITS = ["Conditioned on the active frog limit from the relic tier."];
const snapshot = {
  claims: {
    "heket.skill_1@d1": { type: "declared", status: "declared" },
    "heket.replacement_at_base_limit.v1": {
      type: "rule", status: "observed", limitations: LIMITS,
      evidence: { eligible: 6, confirmed: 6, failed: 0, independent_battles: 2 },
    },
    "zeus.hits_per_living_enemy.v1": {
      type: "rule", status: "contradicted", limitations: [],
      evidence: { eligible: 90, confirmed: 68, failed: 22, independent_battles: 14 },
    },
    "heket.unchecked.v1": { type: "rule", status: "unknown", limitations: [], evidence: {} },
    "heket.stale@d0": { type: "declared", status: "outdated" },
  },
};

const declared = {
  id: "heket.limit.base", section: "mechanics", kind: "declared", evidence: "confirmed",
  text: "Up to 3 frogs can exist at once.",
  claims: ["heket.skill_1@d1"], dependsOn: ["src/data/heroes/heket.json#skills[0]"],
};
const observed = {
  id: "heket.limit.replace", section: "mechanics", kind: "observed", evidence: "observed",
  text: "At the frog limit the replaced frog had the lowest HP in 6 of 6 eligible cases.",
  claims: ["heket.replacement_at_base_limit.v1"],
  sample: { eligible: 6, battles: 2 }, scope: { mode: ["alliance_boss"] }, limitations: LIMITS,
};

function guide(over = {}) {
  return {
    heroId: "heket", guideVersion: 1, maturity: "combat",
    knowledge: { analysisVersion: 1 },
    overview: { statements: [] },
    mechanics: [{ id: "frogs", title: "Frogs", statements: [declared, observed] }],
    abilityLinks: [], behavior: [],
    dependencies: { mandatory: [], enabling: [], amplifying: [], limiting: [] },
    progression: [], gaps: [], takeaways: [],
    meta: { generatedAt: "2026-12-11", sectionHashes: {} },
    ...over,
  };
}
const codes = (g, extra = {}) => validateGuide(g, { hero, snapshot, ...extra }).errors.map((e) => e.code);

test("a guide built only from sourced statements is valid", () => {
  assert.deepEqual(validateGuide(guide(), { hero, snapshot }).errors, []);
});

test("a statement without a source is rejected", () => {
  const bare = { ...declared, id: "x", claims: [], dependsOn: [] };
  assert.ok(codes(guide({ overview: { statements: [bare] } })).includes("NO_SOURCE"));
});

test("an unknown claim id is rejected", () => {
  const bad = { ...declared, id: "x", claims: ["heket.nothing@zz"] };
  assert.ok(codes(guide({ overview: { statements: [bad] } })).includes("UNKNOWN_CLAIM"));
});

test("a hero path that does not resolve is rejected", () => {
  const bad = { ...declared, id: "x", claims: [], dependsOn: ["src/data/heroes/heket.json#skills[9]"] };
  assert.ok(codes(guide({ overview: { statements: [bad] } })).includes("BAD_PATH"));
});

test("claims with unknown or outdated status are never published", () => {
  for (const claim of ["heket.unchecked.v1", "heket.stale@d0"]) {
    const bad = { ...observed, id: "x", claims: [claim] };
    assert.ok(codes(guide({ overview: { statements: [bad] } })).includes("CLAIM_NOT_PUBLISHABLE"), claim);
  }
});

test("a statement cannot claim more than its source supports", () => {
  const strong = { ...observed, id: "x", evidence: "confirmed" };
  assert.ok(codes(guide({ overview: { statements: [strong] } })).includes("OVERSTATED"));
  const validated = { ...observed, id: "y", evidence: "validated" };
  assert.ok(codes(guide({ overview: { statements: [validated] } })).includes("OVERSTATED"));
});

test("numbers must come from the cited sources", () => {
  const bad = { ...declared, id: "x", text: "Up to 7 frogs can exist at once." };
  assert.ok(codes(guide({ overview: { statements: [bad] } })).includes("NUMBER_NOT_IN_SOURCE"));
  const sample = { ...observed, id: "y", text: "The lowest HP frog was replaced in 9 of 9 eligible cases." };
  assert.ok(codes(guide({ overview: { statements: [sample] } })).includes("NUMBER_NOT_IN_SOURCE"));
});

test("a sample with a confirmed count must equal the store", () => {
  const wrong = { ...observed, id: "y", sample: { eligible: 6, battles: 2, confirmed: 5 } };
  assert.ok(codes(guide({ overview: { statements: [wrong] } })).includes("SAMPLE_MISMATCH"));
});

test("an observed statement needs scope and a sample that matches the store", () => {
  const noScope = { ...observed, id: "x", scope: {} };
  assert.ok(codes(guide({ overview: { statements: [noScope] } })).includes("OBSERVED_NEEDS_SCOPE"));
  const wrong = { ...observed, id: "y", sample: { eligible: 7, battles: 2 } };
  assert.ok(codes(guide({ overview: { statements: [wrong] } })).includes("SAMPLE_MISMATCH"));
});

test("limitations of a source claim must be carried by the statement", () => {
  const dropped = { ...observed, id: "x", limitations: [] };
  assert.ok(codes(guide({ overview: { statements: [dropped] } })).includes("LIMITATION_DROPPED"));
});

test("a contradicted claim needs a neutral deviation record that matches the store", () => {
  const zeus = {
    id: "zeus.hits", section: "mechanics", kind: "observed", evidence: "observed",
    text: "Observed hits deviate from the declared 3 hits per living enemy in 22 of 90 eligible cases; the cause is not established.",
    claims: ["zeus.hits_per_living_enemy.v1"], dependsOn: ["src/data/heroes/zeus.json#skills[0]"],
    sample: { eligible: 90, battles: 14 },
    scope: { mode: ["stage"] }, limitations: [], deviation: { failed: 22, eligible: 90 },
  };
  const heroZeus = JSON.parse(readFileSync(new URL("../src/data/heroes/zeus.json", import.meta.url), "utf8"));
  const run = (s) => validateGuide({ ...guide({ overview: { statements: [s] }, mechanics: [], heroId: "zeus" }) },
    { hero: heroZeus, snapshot }).errors.map((e) => e.code);
  assert.deepEqual(run(zeus), []);
  assert.ok(run({ ...zeus, deviation: undefined }).includes("DEVIATION_MISSING"));
  assert.ok(run({ ...zeus, deviation: { failed: 2, eligible: 90 } }).includes("DEVIATION_MISMATCH"));
  assert.ok(run({ ...zeus, text: "The skill text is wrong: 22 of 90 eligible cases deviate." }).includes("JUDGEMENT_WORD"));
});

test("rankings and superlatives are rejected", () => {
  for (const text of ["He is the best support in the game.", "A must-have S-tier unit.", "Extremely powerful frogs."]) {
    const bad = { ...declared, id: "x", text, claims: ["heket.skill_1@d1"] };
    assert.ok(codes(guide({ overview: { statements: [bad] } })).includes("JUDGEMENT_WORD"), text);
  }
});

test("takeaways derive from earlier statements and add no new facts", () => {
  const ok = { id: "t1", section: "takeaways", kind: "conditional", evidence: "observed",
    text: "Replacement took the lowest HP frog in 6 of 6 eligible cases.", derivedFrom: ["heket.limit.replace"] };
  assert.deepEqual(codes(guide({ takeaways: [ok] })), []);
  assert.ok(codes(guide({ takeaways: [{ ...ok, derivedFrom: [] }] })).includes("TAKEAWAY_NO_ORIGIN"));
  assert.ok(codes(guide({ takeaways: [{ ...ok, derivedFrom: ["missing"] }] })).includes("TAKEAWAY_NO_ORIGIN"));
  assert.ok(codes(guide({ takeaways: [{ ...ok, text: "Replacement took the lowest HP frog in 7 of 7 cases." }] })).includes("NUMBER_NOT_IN_SOURCE"));
  assert.ok(codes(guide({ takeaways: [{ ...ok, evidence: "confirmed" }] })).includes("OVERSTATED"));
});

test("diagram links need a statement that exists", () => {
  const link = { from: "frog-limit", to: "replacement", statement: "heket.limit.replace" };
  assert.deepEqual(codes(guide({ abilityLinks: [link] })), []);
  assert.ok(codes(guide({ abilityLinks: [{ ...link, statement: "nope" }] })).includes("LINK_WITHOUT_STATEMENT"));
});

test("duplicate statement ids and a wrong hero are rejected", () => {
  const dup = guide({ overview: { statements: [declared] } });
  assert.ok(codes(dup).includes("DUPLICATE_ID"));
  assert.ok(codes(guide({ heroId: "zeus" })).includes("WRONG_HERO"));
});

test("empty sections are reported as warnings, not errors", () => {
  const result = validateGuide(guide({ progression: [] }), { hero, snapshot });
  assert.deepEqual(result.errors, []);
  assert.ok(result.warnings.some((w) => w.code === "EMPTY_SECTION"));
});
