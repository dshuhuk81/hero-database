import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { generateGuide } from "../scripts/hero-guide/generateGuide.mjs";
import { validateGuide } from "../scripts/hero-guide/validateGuide.mjs";

const load = (path) => JSON.parse(readFileSync(new URL(`../${path}`, import.meta.url), "utf8"));
const snapshot = load("src/data/guides/knowledge-snapshot.json");
const heroOf = (id) => load(`src/data/heroes/${id}.json`);
const build = (id, snap = snapshot) => generateGuide({ hero: heroOf(id), snapshot: snap, date: "2026-12-11" });
const statements = (guide) => [
  ...(guide.overview.statements || []),
  ...guide.mechanics.flatMap((m) => m.statements),
  ...guide.behavior.flatMap((b) => b.statements),
  ...Object.values(guide.dependencies).flat(),
  ...guide.progression,
];

for (const id of ["zeus", "heket", "dionysus", "caishen", "hephaestus", "venus", "nidhogg"]) {
  test(`${id}: the generated guide passes the validator`, () => {
    const result = validateGuide(build(id), { hero: heroOf(id), snapshot });
    assert.deepEqual(result.errors, []);
  });
}

test("the same inputs give byte-identical output", () => {
  assert.equal(JSON.stringify(build("zeus")), JSON.stringify(build("zeus")));
});

test("every skill appears with its declared text unchanged and confirmed", () => {
  const hero = heroOf("heket");
  const guide = build("heket");
  const texts = guide.mechanics.flatMap((m) => m.statements).filter((s) => s.kind === "declared").map((s) => s.text);
  for (const skill of hero.skills) assert.ok(texts.includes(skill.description), skill.name);
  for (const s of guide.mechanics.flatMap((m) => m.statements)) assert.equal(s.evidence, "confirmed");
});

test("Zeus: the contradicted rule is stated neutrally with the store's counts", () => {
  const guide = build("zeus");
  const stated = statements(guide).find((s) => s.claims?.includes("zeus.hits_per_living_enemy.v1"));
  assert.equal(stated.evidence, "observed");
  const ev = snapshot.claims["zeus.hits_per_living_enemy.v1"].evidence;
  assert.deepEqual(stated.deviation, { failed: ev.failed, eligible: ev.eligible });
  assert.match(stated.text, new RegExp(`^Checked: .*Observed: ${ev.confirmed} of ${ev.eligible} eligible cases matched, ${ev.failed} deviated, across ${ev.independent_battles} independent battles; cause not established\\.$`));
  assert.doesNotMatch(stated.text, /wrong|false|incorrect|broken/i);
  const text = guide.mechanics.flatMap((m) => m.statements).find((s) => s.dependsOn?.[0].includes("skills[0].description"));
  assert.equal(text.evidence, "confirmed");
});

test("Heqet: the observed rule carries mode, sample and the store's limitations", () => {
  const stated = statements(build("heket")).find((s) => s.claims?.includes("heket.replacement_at_base_limit.v1"));
  assert.deepEqual(stated.scope.mode, ["alliance_boss"]);
  const ev = snapshot.claims["heket.replacement_at_base_limit.v1"].evidence;
  assert.deepEqual(stated.sample, { eligible: ev.eligible, battles: ev.independent_battles, confirmed: ev.confirmed });
  assert.match(stated.text, new RegExp(`Observed: ${ev.confirmed} of ${ev.eligible} eligible cases matched, across ${ev.independent_battles} independent battles\\.$`));
  assert.deepEqual(stated.limitations, snapshot.claims["heket.replacement_at_base_limit.v1"].limitations);
});

test("the overview carries its facts as label and value pairs next to the sourced sentence", () => {
  const [identity] = build("zeus").overview.statements;
  assert.deepEqual(identity.facts, [
    { label: "Faction", value: "Starglint" }, { label: "Role", value: "Arcane" }, { label: "Class", value: "Mage" },
  ]);
  assert.equal(identity.text, "Faction: Starglint. Role: Arcane. Class: Mage.");
});

test("unclassified cases of a rule are listed as a gap", () => {
  const gaps = build("heket").gaps;
  assert.ok(gaps.some((g) => g.claims.includes("heket.replacement_at_base_limit.v1") && new RegExp(String(snapshot.claims["heket.replacement_at_base_limit.v1"].evidence.ambiguous)).test(g.text)));
});

test("unknown rules and untested hypotheses are never statements, only gaps", () => {
  const guide = generateGuide({
    hero: heroOf("heket"), date: "2026-12-11",
    snapshot: { claims: {
      "heket.new.v1": { type: "rule", status: "unknown", hero: "heket", mechanic: "summon_limit", summary: "A thing was checked.", evidence: { eligible: 0, confirmed: 0, failed: 0, ambiguous: 0, independent_battles: 0 }, limitations: [], coverage: { mode: {} }, scope: {} },
      "heket.idea": { type: "hypothesis", status: "unknown", hero: "heket", mechanic: "multi_hit" },
    } },
  });
  assert.equal(statements(guide).filter((s) => s.kind === "observed").length, 0);
  assert.ok(guide.gaps.some((g) => g.claims.includes("heket.new.v1")));
  assert.ok(guide.gaps.some((g) => g.claims.includes("heket.idea") && /multi hit/.test(g.text)));
});

test("an outdated declared claim is not cited", () => {
  const guide = generateGuide({
    hero: heroOf("heket"), date: "2026-12-11",
    snapshot: { claims: { "heket.skill_1@aaaaaaaaaaaa": { type: "declared", status: "outdated", hero: "heket" } } },
  });
  assert.ok(!JSON.stringify(guide).includes("heket.skill_1@aaaaaaaaaaaa"));
  assert.equal(guide.maturity, "static");
});

test("maturity follows the available knowledge", () => {
  assert.equal(build("nidhogg").maturity, "static");
  assert.equal(build("venus").maturity, "combat");
  assert.equal(build("dionysus").maturity, "combat");
  assert.equal(build("heket").maturity, "combat");
});

test("claims of other heroes are never cited", () => {
  const json = JSON.stringify(build("dionysus"));
  assert.ok(!/zeus\.|heket\.|mazu\./.test(json.replace(/dionysus/g, "")));
});

test("progression and relic come verbatim from the hero data with exact paths", () => {
  const hero = heroOf("zeus");
  const guide = build("zeus");
  assert.equal(guide.progression.length, hero.skills.reduce((n, s) => n + Object.keys(s.upgrades || {}).length, 0));
  const relic = guide.dependencies.amplifying.map((s) => s.text);
  assert.ok(relic.includes(hero.relic.description));
  assert.ok(relic.includes(hero.relic.upgrades.level4));
});

test("section hashes change only for the section whose sources changed", () => {
  const a = build("heket");
  const changed = structuredClone(snapshot);
  changed.claims["heket.replacement_at_base_limit.v1"].evidence.eligible += 1;
  const b = build("heket", changed);
  assert.notEqual(a.meta.sectionHashes.behavior, b.meta.sectionHashes.behavior);
  assert.equal(a.meta.sectionHashes.mechanics, b.meta.sectionHashes.mechanics);
  assert.equal(a.meta.sectionHashes.progression, b.meta.sectionHashes.progression);
});
