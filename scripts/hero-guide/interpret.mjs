// Gameplay interpretation layer: turns the structured effects of a hero (effects/<id>.effects.json)
// plus the validated knowledge snapshot into the content a player reads.
//
//   hero data + effects + snapshot  ->  interpretation  ->  guide page
//
// Every statement carries a class, so the page can say what kind of knowledge it is:
//   fact         read directly from the declared skill or relic text
//   consequence  follows logically from several facts (no new observation needed)
//   implication  what a consequence means for play, stated conditionally
//   potential    mechanically plausible, not tested
//   observed     measured in recorded fights (cites a rule claim from the snapshot)
//   open         a question the data does not settle
// The rules act on effect kinds, scaling stats, requirements and relations, never on a hero id. Everything
// hero-specific (phrases, requirement names, relation reasons) is data in the effects file.

const PROTECTION = new Set(["shield", "heal", "immunity"]);
const SUPPRESSION = new Set(["atk_reduction", "damage_reduction"]);
const KIND_WORD = {
  taunt: "Taunt", mark: "Mark", atk_reduction: "ATK cut", damage_reduction: "Damage reduction", shield: "Shield", heal: "Healing",
  immunity: "Immunity", enhancement: "Enhancement", extra_trigger: "Extra trigger", damage: "Damage", energy: "Energy", buff: "Buff",
  summon: "Summon", resource: "Resource",
};
const KIND_MEANING = {
  shield: "a shield absorbs damage before HP is touched",
  heal: "healing refills HP over time or on a trigger",
  immunity: "immunity blocks damage completely for a short window",
};
const STAT_WORD = { max_hp: "max HP", atk: "ATK" };
const UNIT_SUFFIX = { seconds: " s", energy: " energy" };

const unique = (items) => [...new Set(items)];
const list = (items) => (items.length <= 1 ? items.join("") : `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`);
const top = (series) => (series?.length ? series.reduce((a, b) => (b.level >= a.level ? b : a)) : null);
const num = (n) => (Number.isInteger(n) ? String(n) : n.toFixed(1));
const cap1 = (t) => t.charAt(0).toUpperCase() + t.slice(1);
const low1 = (t) => t.charAt(0).toLowerCase() + t.slice(1);

function textOf(hero, source) {
  const [head, level] = source.split(".");
  const node = head === "relic" ? hero.relic : (hero.skills || []).find((s) => s.id === head);
  if (!node) return undefined;
  return level ? node.upgrades?.[level] : node.description;
}

/** Checks the effects file against the hero data: quotes and series numbers must occur in their source text. */
export function validateEffects(effects, hero) {
  const errors = [];
  const ids = new Set();
  const seen = (text) => String(text).match(/\d+(?:\.\d+)?/g) || [];
  for (const a of effects.atoms || []) {
    if (ids.has(a.id)) errors.push(`${a.id}: duplicate atom id`);
    ids.add(a.id);
    const text = textOf(hero, a.source);
    if (text === undefined) { errors.push(`${a.id}: source ${a.source} does not resolve`); continue; }
    if (!text.includes(a.quote)) errors.push(`${a.id}: quote not found in ${a.source}`);
    for (const key of ["range_m", "interval", "cap"]) {
      if (a[key] !== undefined && !seen(text).includes(String(a[key]))) errors.push(`${a.id}: ${key} ${a[key]} not in ${a.source}`);
    }
    for (const point of [...(a.series || []), ...(a.cooldown?.series || [])]) {
      const t = textOf(hero, point.source);
      if (t === undefined || !seen(t).includes(String(point.value))) errors.push(`${a.id}: value ${point.value} not in ${point.source}`);
    }
  }
  for (const r of effects.relations || []) {
    for (const end of [r.from, r.to]) if (!ids.has(end)) errors.push(`relation ${r.from}->${r.to}: unknown atom ${end}`);
  }
  for (const a of effects.atoms || []) {
    for (const ref of [a.enhances, a.triggered_by]) if (ref && !ids.has(ref)) errors.push(`${a.id}: unknown reference ${ref}`);
    for (const need of a.requires || []) if (!effects.needs?.[need]) errors.push(`${a.id}: requirement ${need} is not described in needs`);
  }
  return errors;
}

export function interpretHero({ hero, effects, snapshot, heroes = [] }) {
  const atoms = effects.atoms;
  const rel = effects.relations || [];
  const needs = effects.needs || {};
  const N = hero.name;
  const P = `${hero.name}'s`;
  const byId = new Map(atoms.map((a) => [a.id, a]));
  const lanes = [
    ...(hero.skills || []).map((s) => ({ key: s.id, name: s.name, isUltimate: Boolean(s.isUltimate), kind: "skill" })),
    ...(hero.relic ? [{ key: "relic", name: hero.relic.name, kind: "relic" }] : []),
  ];
  const laneOf = (a) => a.source.split(".")[0];
  const laneName = (a) => lanes.find((l) => l.key === laneOf(a))?.name ?? laneOf(a);
  const claimFor = (id) => snapshot?.claims?.[id];
  const kindWord = (a) => (KIND_WORD[a.kind] ?? a.kind).toLowerCase();

  const statements = [];
  const state = (cls, text, basis, extra = {}) => {
    const s = { class: cls, text, basis: unique(basis), ...extra };
    statements.push(s);
    return s;
  };

  // --- Capabilities: what the hero brings, grouped by the kind of effect.
  const isSelf = (a) => a.target === "self";
  const taunts = atoms.filter((a) => a.kind === "taunt");
  const suppress = atoms.filter((a) => SUPPRESSION.has(a.kind) && !(a.provides || []).includes("team_damage_reduction"));
  const selfProtect = atoms.filter((a) => PROTECTION.has(a.kind) && isSelf(a));
  const allyProtect = atoms.filter((a) => (PROTECTION.has(a.kind) && !isSelf(a)) || (a.provides || []).includes("team_damage_reduction"));
  const energy = atoms.filter((a) => a.kind === "energy");
  const damage = atoms.filter((a) => a.kind === "damage");
  const buffs = atoms.filter((a) => a.kind === "buff");
  const summons = atoms.filter((a) => a.kind === "summon");
  const caps = [];
  const cap = (id, label, members, summary) => { if (members.length) caps.push({ id, label, atoms: members.map((a) => a.id), summary }); };
  const byLane = (members) => list(unique(members.map(laneName)));
  const described = (members) => {
    const items = unique(members.map((a) => `${laneName(a)} ${a.phrase}`));
    return items.length > 3 ? `${items.slice(0, 3).join("; ")}; and ${items.length - 3} more.` : `${list(items)}.`;
  };
  cap("enemy_control", "Enemy control", taunts, `${byLane(taunts)} ${unique(taunts.map(laneName)).length > 1 ? "make" : "makes"} enemies attack ${N} instead of the team.`);
  cap("damage_suppression", "Damage suppression", suppress, described(suppress));
  cap("self_protection", "Self-protection", selfProtect, `${cap1(list(unique(selfProtect.map(kindWord))))} from ${byLane(selfProtect)}.`);
  cap("ally_protection", "Team protection", allyProtect, described(allyProtect));
  cap("energy", "Energy supply", energy, described(energy));
  cap("buffs", "Ally buffs", buffs, described(buffs));
  cap("damage", "Damage", damage, described(damage));
  cap("summons", "Summons", summons, described(summons));

  // --- Stat dependency: effects scaling with the same stat.
  const scalers = new Map();
  for (const a of atoms) if (a.scales) scalers.set(a.scales, [...(scalers.get(a.scales) || []), a]);

  // --- Engines: generic groupings, named by what the members do together; summaries come from atom phrases and relation reasons.
  const engines = [];
  const whys = (ids) => unique(rel.filter((r) => ids.has(r.from) && ids.has(r.to) && r.why).map((r) => cap1(r.why)));
  if (taunts.length && suppress.length) {
    const members = unique([...taunts, ...suppress, ...atoms.filter((a) => a.kind === "mark")].map((a) => a.id));
    const reasons = whys(new Set(members));
    engines.push({ id: "draw_and_weaken", name: "Draw and weaken", members,
      summary: `${N} controls who the enemy attacks and lowers what enemies deal: ${list(unique([...taunts, ...suppress].map((a) => `${laneName(a)} ${a.phrase}`)))}.${reasons.length ? ` ${reasons.join(". ")}.` : ""}` });
  }
  const protectKinds = unique(selfProtect.map((a) => a.kind));
  if (protectKinds.length >= 3) {
    engines.push({ id: "layered_protection", name: "Layered self-protection", members: selfProtect.map((a) => a.id),
      summary: `${cap1(list(protectKinds.map((k) => KIND_MEANING[k] ?? k)))}. They are separate mechanisms in the skill text; how they combine in a fight is not stated.` });
  }
  const energyGivers = energy.filter((a) => !isSelf(a));
  if (energyGivers.length >= 1 && energy.length >= 2) {
    const provided = new Set(energy.flatMap((a) => a.provides || []));
    const members = unique([...energy.map((a) => a.id), ...atoms.filter((a) => (a.requires || []).some((r) => provided.has(r))).map((a) => a.id)]);
    const reasons = whys(new Set(members));
    engines.push({ id: "energy_economy", name: "Energy economy", members,
      summary: `${N} moves energy around the team: ${list(unique(energy.map((a) => `${laneName(a)} ${a.phrase}`)))}.${reasons.length ? ` ${reasons.join(". ")}.` : ""}` });
  }
  for (const [need, words] of Object.entries(needs)) {
    if (!words.engine) continue;
    const givers = atoms.filter((a) => (a.provides || []).includes(need));
    const takers = atoms.filter((a) => (a.requires || []).includes(need));
    if (!givers.length || !takers.length) continue;
    const ids = new Set([...givers, ...takers].map((a) => a.id));
    for (let i = 0; i < 3; i++) for (const r of rel) if (ids.has(r.from) && (r.type === "enables" || r.type === "enhances")) ids.add(r.to);
    const members = [...ids];
    const reasons = whys(new Set(members));
    engines.push({ id: `need_${need}`, name: words.engine, members,
      summary: `${cap1(list(unique(givers.map((g) => `${laneName(g)} ${g.phrase}`))))}. ${reasons.length ? `${reasons.join(". ")}.` : ""}`.trim() });
  }
  const chain = rel.filter((r) => r.type === "triggers");
  if (chain.length) {
    const ids = new Set(chain.flatMap((r) => [r.from, r.to]));
    for (let i = 0; i < 3; i++) for (const r of rel) {
      if (ids.has(r.to) && (r.type === "enhances" || r.type === "enables")) ids.add(r.from);
      if (ids.has(r.from) && r.type === "enables") ids.add(r.to);
    }
    const members = [...ids];
    const survival = members.some((id) => PROTECTION.has(byId.get(id).kind));
    engines.push({ id: "trigger_chain", name: survival ? "Survival chain" : "Trigger chain", members, summary: `${whys(new Set(members)).join(". ")}.` });
  }

  // --- Graph layout (deterministic): depth by longest path, rows by order.
  const graphFor = (memberIds) => {
    const ids = new Set(memberIds);
    const edges = rel.filter((r) => ids.has(r.from) && ids.has(r.to));
    const depth = new Map([...ids].map((id) => [id, 0]));
    for (let pass = 0; pass < ids.size; pass++) for (const e of edges) depth.set(e.to, Math.max(depth.get(e.to), depth.get(e.from) + 1));
    const columns = new Map();
    for (const id of ids) columns.set(depth.get(id), [...(columns.get(depth.get(id)) || []), id]);
    const nodes = [...ids].map((id) => {
      const a = byId.get(id);
      const col = depth.get(id);
      return { id, column: col, row: columns.get(col).indexOf(id), lane: laneOf(a), laneName: laneName(a), kind: a.kind, label: a.phrase };
    });
    return { nodes, edges: edges.map((e) => ({ from: e.from, to: e.to, type: e.type, why: e.why })), columns: Math.max(...nodes.map((n) => n.column)) + 1 };
  };
  const graphEngines = engines.map((e) => ({ ...e, graph: graphFor(e.members) }));

  // --- Dependencies and limitations.
  const dependencies = { enabling: [], amplifying: [], limiting: [] };
  const into = (bucket, s) => dependencies[bucket].push(s);
  for (const [stat, members] of scalers) {
    if (members.length < 3) continue;
    const word = STAT_WORD[stat] ?? stat;
    into("amplifying", state("consequence", `${members.length} of ${P} effects scale with ${word}: ${list(unique(members.map((a) => `${laneName(a)} (${kindWord(a)})`)))}. Anything that raises ${word} raises every one of them.`,
      members.map((a) => a.id), { priority: 1, short: `${P} effects are built on ${word}: ${members.length} of them are percentages of it.` }));
  }
  for (const need of unique(atoms.flatMap((a) => a.requires || []))) {
    const takers = atoms.filter((a) => (a.requires || []).includes(need));
    const givers = atoms.filter((a) => (a.provides || []).includes(need) && !takers.includes(a));
    const words = needs[need];
    if (!givers.length || !words) continue;
    const giverNames = unique(givers.map(laneName));
    const takerNames = unique(takers.map((t) => `${laneName(t)} (${kindWord(t)})`));
    into("enabling", state("consequence",
      `${words.name} is a precondition. ${list(takerNames)} ${takerNames.length > 1 ? "only act" : "only acts"} on ${words.rest}. ${list(giverNames)} ${giverNames.length > 1 ? "supply" : "supplies"} it.`,
      [...takers.map((t) => t.id), ...givers.map((g) => g.id)], { priority: 1, short: takers.length >= 2 ? `${words.name} is the hinge of ${P} kit: ${takers.length} effects only act on ${words.rest}.` : `${laneName(takers[0])} only acts on ${words.rest}: ${words.name.toLowerCase()} has to be there first.` }));
  }
  for (const a of atoms.filter((x) => x.cooldown?.series?.length && x.duration)) {
    const cdTop = top(a.cooldown.series);
    const cdBase = a.cooldown.series[0];
    const enhancer = atoms.find((x) => x.enhances === a.id && x.kind === "enhancement" && x.series?.length);
    const dur = enhancer ? top(enhancer.series).value : a.duration;
    const base = Math.round((a.duration / cdBase.value) * 100);
    const best = Math.round((dur / cdTop.value) * 100);
    into("limiting", state("consequence",
      `${laneName(a)} is limited by its cooldown. At the start it gives at most ${a.duration} s of ${kindWord(a)} every ${cdBase.value} s (${base}% of the time). Fully upgraded it is at most ${dur} s every ${cdTop.value} s (${best}%).`,
      [a.id, ...(enhancer ? [enhancer.id] : [])], { priority: 1, short: `${laneName(a)} is limited by its cooldown: at most ${dur} s of every ${cdTop.value} s once fully upgraded.`, calc: [{ expr: `${a.duration} / ${cdBase.value}`, result: base }, { expr: `${dur} / ${cdTop.value}`, result: best }] }));
  }
  for (const a of atoms.filter((x) => x.cooldown?.series?.length && !x.duration)) {
    const cd = top(a.cooldown.series);
    into("limiting", state("fact", `${laneName(a)} can trigger at most once every ${cd.value} s.`, [a.id], { priority: 2 }));
  }
  for (const a of atoms.filter((x) => x.kind === "mark" && x.passive)) {
    into("limiting", state("consequence", `${laneName(a)} marks one target only (${a.target}), once, at ${a.trigger}.`, [a.id], { priority: 2 }));
    if (a.duration === undefined) into("limiting", state("open", `The text does not say how long the mark from ${laneName(a)} lasts.`, [a.id]));
  }
  for (const a of atoms.filter((x) => x.cap && x.interval && x.series?.length)) {
    const trigger = byId.get(a.triggered_by);
    const each = top(a.series).value;
    const total = each * a.cap;
    into("limiting", state("consequence", `${laneName(a)}: ${each}% max HP every ${a.interval} s per counted enemy, for at most ${a.cap} enemies, so at most ${total}% max HP every ${a.interval} s.${trigger?.range_m ? ` Only enemies within ${trigger.range_m} m count.` : ""}`,
      [a.id, ...(trigger ? [trigger.id] : [])], { priority: 2, calc: [{ expr: `${a.cap} x ${each}`, result: total }] }));
  }
  for (const a of atoms.filter((x) => x.limit_text)) into("limiting", state("fact", a.limit_text, [a.id], { priority: 2 }));

  // --- Progression: numeric series and functional breakpoints by level.
  const series = [];
  for (const a of atoms) {
    const add = (points, label, unit, extra = {}) => { if (points?.length > 1) series.push({ atom: a.id, label, unit: unit ?? points[0].unit, points: points.map((p) => ({ level: p.level, value: p.value, source: p.source })), ...extra }); };
    add(a.series, `${laneName(a)}: ${a.metric ?? a.series?.[0]?.label ?? a.kind}`, a.series?.[0]?.unit, { per: a.per ?? null, duration: a.duration ?? null });
    if (a.cooldown?.series?.length > 1) add(a.cooldown.series, `${laneName(a)}: cooldown`, "seconds");
  }
  const suffix = (unit) => UNIT_SUFFIX[unit] ?? "%";
  const breakpoints = [];
  for (const a of atoms) {
    const [head, lvl] = a.source.split(".");
    const level = lvl ? Number(lvl.replace("level", "")) : 1;
    if (head === "relic" && (lvl || a.kind === "enhancement")) breakpoints.push({ track: "relic", level, change: a.kind === "enhancement" ? "numeric" : "functional", text: a.phrase, atom: a.id });
    else if (head !== "relic" && lvl && !(a.series || []).some((p) => p.source === a.source) && !(a.cooldown?.series || []).some((p) => p.source === a.source)) {
      breakpoints.push({ track: "skill", level, change: "functional", text: `${laneName(a)}: ${a.phrase}`, atom: a.id });
    }
  }
  for (const s of series) for (const p of s.points) if (p.level > 1) breakpoints.push({ track: s.atom.startsWith("relic") ? "relic" : "skill", level: p.level, change: "numeric", text: `${s.label} ${num(p.value)}${suffix(s.unit)}`, atom: s.atom });
  breakpoints.sort((x, y) => (x.track === y.track ? x.level - y.level : x.track === "skill" ? -1 : 1));
  const functional = breakpoints.filter((b) => b.change === "functional");
  if (functional.length) {
    const levelsOf = (track) => unique(functional.filter((b) => b.track === track).map((b) => b.level));
    const tracks = ["skill", "relic"].filter((t) => levelsOf(t).length);
    const where = list(tracks.map((t) => `${t} ${levelsOf(t).length > 1 ? "levels" : "level"} ${list(levelsOf(t).map(String))}`));
    state("consequence", `Some levels change what the hero does, not only the numbers: ${list(functional.map((b) => `${b.track} level ${b.level}: ${low1(b.text)}`))}.`, functional.map((b) => b.atom),
      { priority: 1, short: `${cap1(where)} add new behavior, not just values.` });
  }

  // --- Protection layers: totals the text allows per use (calculated, labelled as such), with measured markers.
  const layers = [];
  for (const a of atoms.filter((x) => x.scales === "max_hp" && x.series?.length && (x.kind === "shield" || x.kind === "heal") && !x.triggered_by)) {
    const t = top(a.series);
    const total = a.per === "second" && a.duration ? t.value * a.duration : t.value;
    const claim = a.claim ? claimFor(a.claim) : null;
    const measured = claim?.observedValue?.values?.length ? claim.observedValue.values.map((v) => ({ value: v.value, count: v.count })) : null;
    layers.push({ atom: a.id, label: `${laneName(a)}: ${kindWord(a)}`, kind: a.kind, listed: { perStep: t.value, per: a.per ?? null, duration: a.duration ?? null, total, level: t.level },
      measured: measured ? { values: measured, per: a.per ?? null, duration: a.duration ?? null, battles: claim.evidence?.independent_battles, cases: claim.evidence?.eligible } : null });
  }

  // --- Combat behavior: triggers, target selection, and what the fights measured.
  const behavior = [];
  const behave = (s) => behavior.push(s);
  const seenStatus = (c) => c && ["observed", "supported", "contradicted"].includes(c.status);
  for (const a of atoms.filter((x) => x.passive && x.kind === "mark")) {
    const claim = a.claim ? claimFor(a.claim) : null;
    const observed = seenStatus(claim);
    behave(state(observed ? "observed" : "fact", `At ${a.trigger}, ${laneName(a)} ${a.phrase}.`, [a.id], { claims: claim ? [a.claim] : [], priority: 2,
      evidence: observed ? { cases: claim.evidence.eligible, battles: claim.evidence.independent_battles, matched: claim.evidence.confirmed } : undefined }));
  }
  for (const a of atoms.filter((x) => x.passive && x.kind === "immunity" && x.series?.length)) {
    const trigger = (a.claims || []).filter((c) => c.role === "trigger").map((c) => [c.id, claimFor(c.id)]).find(([, c]) => seenStatus(c) && c.evidence.eligible > 0);
    const text = `${laneName(a)} fires on its own once ${N} has taken ${num(a.series[0].value)}% of max HP in damage${a.series.length > 1 ? ` (${num(top(a.series).value)}% from skill level ${top(a.series).level})` : ""} and its cooldown is over. It is not cast.`;
    if (trigger) {
      const [id, c] = trigger;
      const failed = c.evidence.failed;
      behave(state(failed > 0 ? "open" : "observed", `${text} In recorded fights ${c.evidence.confirmed} of ${c.evidence.eligible} triggers followed that rule${failed ? `; ${failed} started while the cooldown still seemed to be running, and the cause is not established` : ""}.`, [a.id],
        { claims: [id], priority: 2, evidence: { cases: c.evidence.eligible, battles: c.evidence.independent_battles, matched: c.evidence.confirmed } }));
    } else behave(state("fact", text, [a.id], { priority: 2 }));
  }
  for (const a of atoms.filter((x) => (x.kind === "shield" || x.kind === "heal") && x.claim && claimFor(x.claim)?.observedValue)) {
    const c = claimFor(a.claim);
    const listed = top(a.series).value;
    const vals = c.observedValue.values;
    if (vals.every((v) => Math.abs(v.value - listed) <= listed * 0.05)) continue;
    const per = a.kind === "heal" ? " per tick" : "";
    behave(state("open", `${laneName(a)} ${a.phrase}: ${list(vals.map((v) => `${num(v.value)}% of max HP${per} (${v.count} of ${c.evidence.eligible} measurements)`))}; the skill text lists ${listed}% at level ${top(a.series).level}. The cause is not established.`,
      [a.id], { claims: [a.claim], priority: 2, evidence: { cases: c.evidence.eligible, battles: c.evidence.independent_battles } }));
  }
  const told = new Set(behavior.flatMap((b) => b.basis));
  for (const a of atoms.filter((x) => x.trigger && !told.has(x.id) && !x.behavior_text)) behave(state("fact", `When ${a.trigger}, ${laneName(a)} ${a.phrase}.`, [a.id], { priority: 2 }));
  for (const a of atoms.filter((x) => x.behavior_text)) behave(state("fact", a.behavior_text, [a.id], { priority: 2 }));

  // --- Team-building: interactions are written per hero in the effects file and matched against the declared
  // skill and relic text of the other heroes. A shared tag alone never creates an entry.
  const sentenceWith = (text, re) => {
    const parts = String(text).split(/(?<=[.!?])\s+|\n+/);
    const hit = parts.find((p) => re.test(p)) ?? "";
    return hit.length > 180 ? `${hit.slice(0, 177)}...` : hit;
  };
  const textsOf = (h) => [
    ...(h.skills || []).flatMap((sk) => [{ name: sk.name, text: sk.description }, ...Object.values(sk.upgrades || {}).map((t) => ({ name: sk.name, text: t }))]),
    ...(h.relic ? [{ name: h.relic.name, text: h.relic.description }, ...Object.values(h.relic.upgrades || {}).map((t) => ({ name: h.relic.name, text: t }))] : []),
  ].filter((x) => typeof x.text === "string");
  const team = [];
  for (const it of effects.interactions || []) {
    const res = (it.match || []).map((m) => new RegExp(m, "i"));
    const ex = it.exclude ? new RegExp(it.exclude, "i") : null;
    const found = [];
    for (const h of heroes) {
      if (h.id === hero.id) continue;
      const hit = textsOf(h).find((x) => res.some((re) => re.test(x.text)) && !(ex && ex.test(sentenceWith(x.text, res.find((re) => re.test(x.text))))));
      if (hit) found.push({ id: h.id, name: h.name, skill: hit.name, quote: sentenceWith(hit.text, res.find((re) => re.test(hit.text))) });
    }
    if (found.length) team.push({ id: it.id, relation: it.relation ?? "shared", label: it.title, why: it.why, status: it.status ?? "plausible", conditions: it.conditions || [], basis: it.basis, count: found.length, heroes: found.slice(0, 8) });
  }

  // --- Identity.
  const identity = {
    headline: `${N} is a ${hero.faction} ${String(hero.class).toLowerCase()}${hero.role ? ` (${hero.role})` : ""}.`,
    summary: caps.length ? `${N} combines ${list(caps.map((c) => low1(c.label)))}. ${engines.length ? `The kit works as ${list(engines.map((e) => e.name.toLowerCase()))}.` : ""}`.trim() : "",
  };

  // --- Editorial layer: hand-written, specific statements, each tied to atoms; tiers say how prominent they are.
  const ed = effects.editorial;
  const atomPhrase = (id) => byId.get(id)?.phrase;
  const editorial = ed ? {
    title: ed.title, tagline: ed.tagline, intro: ed.intro, contribution: ed.contribution, basis: ed.basis || [], highlights: ed.highlights || [],
    insights: (ed.insights || []).map((i) => ({ ...i, tier: "primary" })),
  } : null;
  const story = (effects.story || []).map((st) => {
    const stateAtoms = [...(st.parallel || []), ...(st.conditional || []).map((c) => c.atom)];
    const notes = behavior.filter((b) => (b.class === "open" || (b.class === "observed" && /recorded fights/.test(b.text))) && b.basis.some((id) => stateAtoms.includes(id)));
    return {
      id: st.id, lane: st.lane, title: st.title, lead: st.lead, tier: "primary",
      together: (st.parallel || []).map((id) => ({ atom: id, text: atomPhrase(id) })),
      conditional: (st.conditional || []).map((c) => ({ atom: c.atom, if: c.if, text: atomPhrase(c.atom), matters: byId.get(c.atom)?.matters })),
      notes: notes.map((n) => ({ id: n.id ?? null, class: n.class, text: n.text, claims: n.claims || [] })),
    };
  });

  const cycles = atoms.filter((a) => a.cooldown?.series?.length > 1 && a.duration).map((a) => {
    const first = a.cooldown.series[0], last = top(a.cooldown.series);
    const enhancer = atoms.find((x) => x.enhances === a.id && x.kind === "enhancement" && x.series?.length);
    const dur = enhancer ? top(enhancer.series).value : a.duration;
    return { atom: a.id, lane: laneOf(a), skill: laneName(a), what: kindWord(a), rows: [
      { label: `Skill level ${first.level}`, duration: a.duration, cooldown: first.value, share: Math.round((a.duration / first.value) * 100) },
      { label: `Skill level ${last.level}${enhancer ? " with the relic" : ""}`, duration: dur, cooldown: last.value, share: Math.round((dur / last.value) * 100) }] };
  });

  // --- Brings: a few merged groups, each with at most two short lines that name their skill.
  const groups = [
    { id: "control", title: "Enemy control", kinds: ["taunt", "mark"] },
    { id: "suppression", title: "Lower enemy damage", kinds: ["atk_reduction", "damage_reduction"] },
    { id: "protection", title: "Protection", kinds: ["shield", "heal", "immunity"] },
    { id: "support", title: "Team support", kinds: ["energy", "buff"] },
    { id: "offense", title: "Offense", kinds: ["damage", "summon"] },
  ];
  const brings = groups.map((g) => {
    const members = atoms.filter((a) => g.kinds.includes(a.kind) && !a.triggered_by && !(g.id === "support" && isSelf(a)));
    const lines = members.slice(0, 2).map((a) => ({ atom: a.id, lane: laneOf(a), skill: laneName(a), text: a.phrase }));
    return { id: g.id, title: g.title, lanes: unique(lines.map((l) => l.lane)), lines, more: Math.max(0, members.length - 2), atoms: members.map((a) => a.id) };
  }).filter((g) => g.atoms.length);
  const central = new Set(editorial?.basis || []);
  brings.sort((x, y) => y.atoms.filter((id) => central.has(id)).length - x.atoms.filter((id) => central.has(id)).length);

  // --- Progression: what a level changes. numeric = a value moves, functional = new behaviour, transformation = a new kind of effect.
  const baseKinds = new Set(atoms.filter((a) => !/\.(level\d+)$/.test(a.source) && !(a.source.startsWith("relic") && a.source.includes("level"))).map((a) => a.kind));
  const changes = [];
  for (const a of atoms) {
    const [head, lvl] = a.source.split(".");
    const track = head === "relic" ? "relic" : "skill";
    if (lvl) changes.push({ track, level: Number(lvl.replace("level", "")), lane: head, atom: a.id, change: !baseKinds.has(a.kind) && ["extra_trigger", "summon", "taunt"].includes(a.kind) ? "transformation" : "functional", text: a.phrase, matters: a.matters ?? null });
  }
  const numericRows = series.map((sr) => ({ atom: sr.atom, lane: laneOf(byId.get(sr.atom)), track: sr.atom.startsWith("relic") ? "relic" : "skill", label: sr.label, unit: sr.unit, points: sr.points.map((p) => ({ level: p.level, value: p.value })) }));
  const levelsOf = (track) => unique([...changes.filter((c) => c.track === track).map((c) => c.level), ...numericRows.filter((r) => r.track === track).flatMap((r) => r.points.map((p) => p.level))]).sort((x, y) => x - y);
  const progression = { tracks: ["skill", "relic"].filter((t) => levelsOf(t).length > 0).map((t) => ({ track: t, levels: [1, ...levelsOf(t).filter((l) => l > 1)] })), changes, numeric: numericRows };

  // --- Mechanic explorer: the rules a reader can switch (target, casts, conditions, levels). Only declared requirements, gates
  // and triggers are used; nothing is simulated. Authoring lives in effects.explorer, rule evaluation in src/utils/mechanicExplorer.js.
  const parseGate = (src) => {
    const [head, lvl] = src.split(".");
    const level = lvl ? Number(lvl.replace("level", "")) : null;
    if (head === "relic") return { track: "relic", level: level ?? 1 };
    return level ? { track: "skill", level } : null;
  };
  const sideOf = (a, seen = new Set()) => {
    if (a.side) return a.side;
    const t = String(a.target || "");
    if (/\bself\b/.test(t)) return "self";
    if (!t) { const ref = byId.get(a.enhances || a.triggered_by); return ref && !seen.has(ref.id) ? sideOf(ref, new Set([...seen, a.id])) : "self"; }
    if (a.kind === "damage") return "enemies";
    if (/\ball(y|ies|ied)\b/i.test(t) && !/enem/i.test(t)) return "allies";
    if (/enem|marked|units/i.test(t)) return "enemies";
    return "allies";
  };
  const exAuthor = effects.explorer;
  const explorer = exAuthor ? (() => {
    const provided = new Set(atoms.flatMap((a) => a.provides || []));
    const wanted = unique(atoms.flatMap((a) => a.requires || []));
    const manual = unique([...wanted.filter((n) => !provided.has(n)), ...(exAuthor.manual_needs || [])]);
    return {
      lead: exAuthor.lead,
      hero: { id: hero.id, name: hero.name },
      targets: exAuthor.targets || [],
      casts: exAuthor.cast || [],
      conditions: exAuthor.conditions || [],
      needs: manual.map((id) => ({ id, name: needs[id].name, label: exAuthor.need_labels?.[id] ?? needs[id].name })),
      needNames: Object.fromEntries(Object.entries(needs).map(([id, n]) => [id, n.name])),
      tracks: progression.tracks.map((t) => ({ track: t.track, levels: t.levels })),
      defaults: exAuthor.defaults || {},
      effects: atoms.map((a) => ({
        id: a.id, lane: laneOf(a), skill: laneName(a), kind: a.kind, phrase: a.phrase, quote: a.quote, side: sideOf(a),
        gate: parseGate(a.source), requires: a.requires || [], provides: a.provides || [], enhances: a.enhances ?? null, triggeredBy: a.trigger_optional ? null : (a.triggered_by ?? null),
        passive: Boolean(a.passive), onlyTarget: a.only_target ?? null, requiresPrior: Boolean(a.requires_prior), priorNote: a.prior_note ?? null, assumption: a.assumption ?? null,
        value: a.series?.length ? { unit: a.series[0].unit, per: a.per ?? null, label: a.metric ?? null, points: a.series.map((p) => ({ level: p.level, value: p.value })) } : null,
      })),
    };
  })() : null;

  // --- Simplified dependencies: a title and one line each; generic needs such as staying alive are not listed.
  const depList = { enabling: [], amplifying: [], limiting: [] };
  for (const need of unique(atoms.flatMap((a) => a.requires || []))) {
    const takers = atoms.filter((a) => (a.requires || []).includes(need));
    const words = needs[need];
    if (!words) continue;
    depList.enabling.push({ title: words.name, line: `Required for ${list(unique(takers.map((t) => `${laneName(t)} (${kindWord(t)})`)))}.`, basis: takers.map((t) => t.id) });
  }
  for (const [stat, members] of scalers) {
    if (members.length < 3) continue;
    depList.amplifying.push({ title: cap1(STAT_WORD[stat] ?? stat), line: `${members.length} effects are percentages of it: ${list(unique(members.map((a) => laneName(a))))}.`, basis: members.map((a) => a.id) });
  }
  for (const a of atoms.filter((x) => x.cooldown?.series?.length && x.duration)) {
    const cd = top(a.cooldown.series);
    depList.limiting.push({ title: `${laneName(a)} cooldown`, line: `At most ${a.duration} s of ${kindWord(a)} every ${cd.value} s at the highest listed level.`, basis: [a.id] });
  }
  for (const a of atoms.filter((x) => x.limit_text)) depList.limiting.push({ title: laneName(a), line: a.limit_text, basis: [a.id] });
  for (const a of atoms.filter((x) => x.kind === "mark" && x.passive)) depList.limiting.push({ title: `${laneName(a)} mark`, line: `Marks one target (${a.target}), once, at ${a.trigger}.`, basis: [a.id] });

  const takeaways = statements.filter((s) => s.priority === 1 && s.short).map((s) => ({ text: s.short, class: s.class, basis: s.basis }));
  return {
    lanes, atoms: atoms.map((a) => ({ id: a.id, lane: laneOf(a), kind: a.kind, phrase: a.phrase, quote: a.quote, source: a.source })),
    identity, kit: lanes.map((l) => ({ key: l.key, name: l.name, kinds: unique(atoms.filter((a) => laneOf(a) === l.key).map((a) => a.kind)) })),
    capabilities: caps, engines: graphEngines, dependencies, series, breakpoints, layers, behavior, team, takeaways,
    editorial, cycles, explorer, story, brings, progression, dependencyList: depList,
    statements: statements.map((s, i) => ({ id: `s${i + 1}`, ...s })),
  };
}
