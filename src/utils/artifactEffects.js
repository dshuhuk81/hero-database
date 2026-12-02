/*
 * Recommended artifact effects per equipped position, as stored in a hero's
 * JSON under `artifactEffects`:
 *
 *   "artifactEffects": {
 *     "1": ["M-DMG Bonus", "CRIT Rate", "CRIT DMG Bonus", "Hit Bonus"],
 *     "2": ["CRIT RES", "Dodge Rate"],
 *     ...
 *   }
 *
 * Names must match an effect name in src/data/artifact-recipe.json (case does
 * not matter) and must be able to appear on that slot. A slot may list fewer
 * than four effects: the remaining Awakened Effect lines are not used.
 */

export const ARTIFACT_SLOTS = ["1", "2", "3", "4"];
export const MAX_EFFECTS = 4;

/* Returns [] when the hero has no recommendation; throws on invalid data. */
export function resolveArtifactEffects(data, spec, heroId = "hero") {
  if (spec == null) return [];
  if (typeof spec !== "object" || Array.isArray(spec)) {
    throw new Error(`${heroId}: artifactEffects must be an object keyed by slot "1"-"4"`);
  }
  const byName = new Map(Object.entries(data.STAT).map(([id, s]) => [s.n.toLowerCase(), Number(id)]));

  for (const key of Object.keys(spec)) {
    if (!ARTIFACT_SLOTS.includes(key)) throw new Error(`${heroId}: unknown artifact slot "${key}"`);
  }

  return ARTIFACT_SLOTS.filter(slot => spec[slot] != null).map(slot => {
    const names = spec[slot];
    if (!Array.isArray(names)) throw new Error(`${heroId}: artifactEffects["${slot}"] must be a list`);
    if (names.length > MAX_EFFECTS) {
      throw new Error(`${heroId}: slot ${slot} lists ${names.length} effects, at most ${MAX_EFFECTS} fit`);
    }
    const pool = data.POOLS[slot];
    const seen = new Set();
    const effects = names.map(name => {
      const id = byName.get(String(name).trim().toLowerCase());
      if (id == null) throw new Error(`${heroId}: slot ${slot}: unknown effect "${name}"`);
      if (!pool.includes(id)) throw new Error(`${heroId}: slot ${slot}: "${name}" cannot roll on this slot`);
      if (seen.has(id)) throw new Error(`${heroId}: slot ${slot}: "${name}" is listed twice`);
      seen.add(id);
      return { id, name: data.STAT[String(id)].n };
    });
    return { slot, effects, unused: MAX_EFFECTS - effects.length };
  });
}
