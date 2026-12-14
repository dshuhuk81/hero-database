import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync, existsSync } from "node:fs";
import { interpretHero, validateEffects } from "../scripts/hero-guide/interpret.mjs";
import { validateGuide } from "../scripts/hero-guide/validateGuide.mjs";
import { generateGuide } from "../scripts/hero-guide/generateGuide.mjs";

const read = (p) => JSON.parse(readFileSync(new URL(`../${p}`, import.meta.url), "utf8"));
const snapshot = read("src/data/guides/knowledge-snapshot.json");
const heroes = readdirSync(new URL("../src/data/heroes/", import.meta.url)).filter((f) => f.endsWith(".json")).map((f) => read(`src/data/heroes/${f}`));
const withEffects = readdirSync(new URL("../src/data/guides/effects/", import.meta.url)).filter((f) => f.endsWith(".effects.json")).map((f) => f.replace(".effects.json", ""));
const load = (id) => ({ hero: read(`src/data/heroes/${id}.json`), effects: read(`src/data/guides/effects/${id}.effects.json`) });

test("every effects file matches its hero text: quotes, numbers, references", () => {
  for (const id of withEffects) {
    const { hero, effects } = load(id);
    assert.deepEqual(validateEffects(effects, hero), [], id);
  }
});

test("a changed quote, series number or requirement name is reported", () => {
  const { hero, effects } = load("venus");
  const bad = structuredClone(effects);
  bad.atoms[0].quote = "Taunting nobody";
  bad.atoms.find((a) => a.id === "sanctuary.shield").series[3].value = 12;
  bad.atoms.find((a) => a.id === "love.reduction").requires = ["unknown_need"];
  const errors = validateEffects(bad, hero).join("\n");
  assert.match(errors, /quote not found/);
  assert.match(errors, /value 12 not in/);
  assert.match(errors, /unknown_need is not described/);
});

test("interpretation is generated for heroes with effects and passes the guide validator", () => {
  for (const id of withEffects) {
    const { hero, effects } = load(id);
    const guide = generateGuide({ hero, snapshot, date: "2026-01-01", effects, heroes });
    assert.ok(guide.interpretation, id);
    const { errors } = validateGuide(guide, { hero, snapshot, effects });
    assert.deepEqual(errors, [], id);
  }
});

test("heroes without an effects file keep the plain guide", () => {
  const hero = read("src/data/heroes/heket.json");
  if (existsSync(new URL("../src/data/guides/effects/heket.effects.json", import.meta.url))) return;
  assert.equal(generateGuide({ hero, snapshot, date: "2026-01-01" }).interpretation, undefined);
});

test("the validator rejects invented numbers, unknown atoms, judgement words and unpublished claims", () => {
  const { hero, effects } = load("venus");
  const guide = generateGuide({ hero, snapshot, date: "2026-01-01", effects, heroes });
  const broken = structuredClone(guide);
  broken.interpretation.statements.push({ id: "x1", class: "consequence", text: "Her shield absorbs 777% of max HP and is the best in the game.", basis: ["nope"], claims: ["missing.claim"] });
  const { errors } = validateGuide(broken, { hero, snapshot, effects });
  const text = errors.map((e) => e.message).join("\n");
  assert.match(text, /number 777/);
  assert.match(text, /basis must name effect atoms/);
  assert.match(text, /judgement wording/);
  assert.match(text, /not in the snapshot/);
});

test("statements carry a class, atoms and, when observed, a claim", () => {
  for (const id of withEffects) {
    const { hero, effects } = load(id);
    const ip = interpretHero({ hero, effects, snapshot, heroes });
    assert.ok(ip.statements.length > 0, id);
    for (const s of ip.statements) {
      assert.ok(["fact", "consequence", "implication", "potential", "observed", "open"].includes(s.class));
      assert.ok(s.basis.length > 0);
      if (s.class === "observed") assert.ok(s.claims?.length);
    }
  }
});

test("team possibilities never list the hero itself", () => {
  for (const id of withEffects) {
    const { hero, effects } = load(id);
    const ip = interpretHero({ hero, effects, snapshot, heroes });
    for (const t of ip.team) assert.ok(!t.heroes.some((h) => h.id === id), `${id} lists itself under ${t.id}`);
  }
});

test("the interpretation rules name no hero and no hero-specific skill", () => {
  const source = readFileSync(new URL("../scripts/hero-guide/interpret.mjs", import.meta.url), "utf8");
  for (const h of heroes) {
    assert.ok(!new RegExp(`["'\`]${h.id}["'\`]`, "i").test(source), `rules mention ${h.id}`);
  }
  for (const word of ["Adoration", "Sanctuary", "Inviolable", "Echo", "Ingot"]) assert.ok(!source.includes(word), `rules mention ${word}`);
});

test("a contradicted measurement is shown as an open question, never hidden", () => {
  const { hero, effects } = load("venus");
  const ip = interpretHero({ hero, effects, snapshot, heroes });
  const open = ip.statements.filter((s) => s.class === "open").map((s) => s.text).join("\n");
  assert.match(open, /Morning Star Veil.*25% of max HP/);
  assert.match(open, /cause is not established/);
});

// --- Mechanic explorer: rules, not simulation.
import { defaultSelection, computeStates, valueAt } from "../src/utils/mechanicExplorer.js";

const explorerOf = (id) => {
  const { hero, effects } = load(id);
  return interpretHero({ hero, effects, snapshot, heroes }).explorer;
};
const stateOf = (data, patch, effectId) => {
  const sel = defaultSelection(data);
  Object.assign(sel, patch, { casts: { ...sel.casts, ...(patch.casts || {}) }, conditions: { ...sel.conditions, ...(patch.conditions || {}) }, needs: { ...sel.needs, ...(patch.needs || {}) }, levels: { ...sel.levels, ...(patch.levels || {}) } });
  return computeStates(data, sel).get(effectId);
};

test("explorer: a condition that needs a mark applies only where the mark is declared", () => {
  const ex = explorerOf("venus");
  assert.equal(stateOf(ex, { target: "strongest" }, "love.reduction").state, "active");
  assert.equal(stateOf(ex, { target: "other" }, "love.reduction").state, "off");
  assert.equal(stateOf(ex, { target: "other", casts: { skill_1: true } }, "love.reduction").state, "active");
});

test("explorer: an effect that needs a prior state stays unknown when only its own cast provides it", () => {
  const ex = explorerOf("venus");
  const s = stateOf(ex, { target: "other", casts: { skill_1: true } }, "sanctuary.atk_down");
  assert.equal(s.state, "unknown");
  assert.match(s.reason, /not stated/);
  assert.equal(stateOf(ex, { target: "strongest", casts: { skill_1: true } }, "sanctuary.atk_down").state, "active");
  assert.equal(stateOf(ex, { target: "strongest" }, "sanctuary.atk_down").state, "off");
});

test("explorer: level gates lock effects and values follow the selected level", () => {
  const ex = explorerOf("venus");
  assert.equal(stateOf(ex, { levels: { relic: 2 } }, "relic.ally_reduction").state, "locked");
  assert.equal(stateOf(ex, { levels: { relic: 3 }, target: "strongest" }, "relic.ally_reduction").state, "active");
  const shield = ex.effects.find((e) => e.id === "sanctuary.shield");
  assert.equal(valueAt(shield, { skill: 1, relic: 1 }), "8% max HP per second");
  assert.equal(valueAt(shield, { skill: 4, relic: 1 }), "11% max HP per second");
});

test("explorer: a taunt-fed effect follows whichever declared source is active", () => {
  const ex = explorerOf("venus");
  const heal = (patch) => stateOf(ex, { levels: { relic: 4 }, ...patch }, "relic.regen").state;
  assert.equal(heal({}), "off");
  assert.equal(heal({ casts: { skill_1: true } }), "active");
  assert.equal(heal({ conditions: { inviolable: true } }), "active");
});

test("explorer works for a different hero type without changes to the rules", () => {
  const ex = explorerOf("zeus");
  assert.equal(stateOf(ex, {}, "overload.stacks").state, "off");
  assert.equal(stateOf(ex, { needs: { ally_buff: true } }, "overload.stacks").state, "active");
  assert.equal(stateOf(ex, { casts: { skill_1: true } }, "relic.echo_cast").state, "off");
  assert.equal(stateOf(ex, { casts: { skill_1: true, skill_3: true } }, "relic.echo_cast").state, "active");
  const cai = explorerOf("caishen");
  assert.equal(stateOf(cai, { needs: { ally_low_hp: true } }, "fortune.heal").state, "active");
});

test("the explorer rules name no hero", () => {
  const source = readFileSync(new URL("../src/utils/mechanicExplorer.js", import.meta.url), "utf8");
  for (const h of heroes) assert.ok(!new RegExp(`["'\`]${h.id}["'\`]`, "i").test(source), `explorer mentions ${h.id}`);
  for (const word of ["Adoration", "Sanctuary", "Inviolable", "Echo", "Ingot"]) assert.ok(!source.includes(word), `explorer mentions ${word}`);
});
