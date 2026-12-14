// Rule evaluation and markup for the mechanic explorer of a hero guide. It answers one question: under the chosen
// conditions, which declared effects apply? It never computes combat results. An effect is
//   active   all of its declared requirements are met
//   off      a requirement is not met (the reason names it)
//   locked   a skill or relic level gate is not reached
//   unknown  the text does not settle it (declared per effect as priorNote)
// Used at build time (initial markup) and in the browser (re-render on every change).

const SUFFIX = { percent: "%", percent_max_hp: "% max HP", seconds: " s", energy: " energy" };

export function defaultSelection(data) {
  const levelOf = (track) => {
    const t = data.tracks.find((x) => x.track === track);
    return data.defaults?.[track] ?? (t ? t.levels[t.levels.length - 1] : 1);
  };
  return {
    target: data.defaults?.target ?? data.targets[0]?.id ?? null,
    casts: Object.fromEntries(data.casts.map((c) => [c.lane, false])),
    conditions: Object.fromEntries(data.conditions.map((c) => [c.id, false])),
    needs: Object.fromEntries(data.needs.map((n) => [n.id, false])),
    levels: { skill: levelOf("skill"), relic: levelOf("relic") },
  };
}

export function valueAt(effect, levels) {
  if (!effect.value) return null;
  const track = effect.lane === "relic" ? "relic" : "skill";
  const point = effect.value.points.filter((p) => p.level <= levels[track]).pop();
  if (!point) return null;
  const n = Number.isInteger(point.value) ? String(point.value) : point.value.toFixed(1);
  return `${n}${SUFFIX[effect.value.unit] ?? "%"}${effect.value.per ? ` per ${effect.value.per}` : ""}`;
}

export function computeStates(data, sel) {
  const byId = new Map(data.effects.map((e) => [e.id, e]));
  const castLanes = new Set(data.casts.map((c) => c.lane));
  const conditionOf = new Map(data.conditions.flatMap((c) => c.atoms.map((id) => [id, c])));
  const targetLabel = (id) => data.targets.find((t) => t.id === id)?.label ?? id;
  let states = new Map();
  for (let pass = 0; pass < 5; pass++) {
    const next = new Map();
    const isOn = (id) => ["active", "unknown"].includes(states.get(id)?.state);
    const providers = (need, self) => data.effects.filter((p) => p.id !== self && p.provides.includes(need) && states.get(p.id)?.state === "active");
    for (const e of data.effects) {
      let r = { state: "active", reason: null };
      const gate = e.gate;
      if (gate && sel.levels[gate.track] < gate.level) r = { state: "locked", reason: `Unlocks at ${gate.track} level ${gate.level}` };
      else if (castLanes.has(e.lane) && !e.passive && !sel.casts[e.lane]) r = { state: "off", reason: "Not cast" };
      else if (e.onlyTarget && data.targets.length && sel.target !== e.onlyTarget) r = { state: "off", reason: `Only on: ${targetLabel(e.onlyTarget)}` };
      else if (conditionOf.has(e.id) && !sel.conditions[conditionOf.get(e.id).id]) r = { state: "off", reason: `Needs: ${conditionOf.get(e.id).label}` };
      else {
        for (const ref of [e.triggeredBy, e.kind === "extra_trigger" ? null : e.enhances]) {
          if (ref && byId.has(ref) && !isOn(ref)) { r = { state: "off", reason: `Needs ${byId.get(ref).skill} to apply` }; break; }
        }
        if (r.state === "active") {
          for (const need of e.requires) {
            if (sel.needs[need]) continue;
            const given = providers(need, e.id);
            if (!given.length) { r = { state: "off", reason: `Needs ${data.needNames[need] ?? need}` }; break; }
            if (e.requiresPrior && given.every((p) => p.lane === e.lane)) r = { state: "unknown", reason: e.priorNote };
          }
        }
      }
      next.set(e.id, r);
    }
    states = next;
  }
  return states;
}

const esc = (t) => String(t ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
const cap = (t) => t.charAt(0).toUpperCase() + t.slice(1);
const SIDE = (data) => ({ self: data.hero.name, enemies: "Enemies", allies: "Allies" });

const STATE_WORD = { active: "Applies", unknown: "Unclear", off: "Does not apply", locked: "Locked" };

function row(e, st, sel, icons, selectedId) {
  const v = st.state === "active" || st.state === "unknown" ? valueAt(e, sel.levels) : null;
  return `<li class="mx-fx mx-fx--${st.state}${selectedId === e.id ? " is-selected" : ""}">` +
    `<button type="button" data-fx="${esc(e.id)}" aria-pressed="${selectedId === e.id}" title="${esc(cap(e.phrase))}">` +
    `<span class="sr-only">${STATE_WORD[st.state]}: </span>` +
    (icons[e.lane] ? `<img src="${esc(icons[e.lane])}" alt="" width="48" height="48" loading="lazy">` : "") +
    `<span class="mx-fx-body"><strong>${esc(e.skill)}</strong><span>${esc(cap(e.phrase))}</span>` +
    (st.reason ? `<em>${esc(st.reason)}</em>` : "") + `</span>` +
    (v ? `<b class="mx-val">${esc(v)}</b>` : "") + `</button></li>`;
}

export function renderEffects(data, states, sel, icons, layout, selectedId, showOff = false) {
  const order = { active: 0, unknown: 1, off: 2, locked: 3 };
  const list = (items) => items.map((e) => row(e, states.get(e.id), sel, icons, selectedId)).join("");
  const sorted = (items) => [...items].sort((a, b) => order[states.get(a.id).state] - order[states.get(b.id).state]);
  const sides = SIDE(data);
  return ["enemies", "self", "allies"].map((side) => {
    const items = data.effects.filter((e) => e.side === side);
    if (!items.length) return "";
    const head = side === "self" ? `<img class="mx-actor-art" src="${esc(icons.__hero ?? "")}" alt="" width="72" height="72">` : "";
    const isLive = (e) => ["active", "unknown"].includes(states.get(e.id).state);
    const live = items.filter((e) => states.get(e.id).state === "active").length;
    const shown = sorted(items).filter((e) => showOff || isLive(e));
    const hidden = items.length - items.filter(isLive).length;
    const toggle = hidden > 0 ? `<button type="button" class="mx-more" data-mx-more aria-pressed="${showOff}">${showOff ? "Hide" : "Show"} ${hidden} inactive</button>` : "";
    const body = shown.length ? `<ul>${list(shown)}</ul>` : `<p class="mx-none">Nothing applies under these conditions.</p>`;
    return `<section class="mx-actor mx-actor--${side}"><header>${head}<h3>${esc(sides[side])}</h3><span>${live} of ${items.length} apply</span></header>${body}${toggle}</section>`;
  }).join("");
}

export function summarize(data, states) {
  const live = data.effects.filter((e) => states.get(e.id).state === "active").length;
  return `${live} of ${data.effects.length} effects apply.`;
}

export function renderDetail(data, states, id) {
  const e = data.effects.find((x) => x.id === id);
  if (!e) return `<p class="mx-detail-empty">Select an effect to see the exact skill text behind it.</p>`;
  const st = states.get(id);
  return `<blockquote>${esc(e.quote)}</blockquote><p><strong>${esc(e.skill)}</strong>${st.reason ? ` - ${esc(st.reason)}` : ""}</p>` +
    (e.assumption && (st.state === "active" || st.state === "unknown") ? `<p class="mx-assume">${esc(e.assumption)}</p>` : "");
}
