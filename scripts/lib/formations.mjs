// Validation for src/data/formations.json (Formations page).
export const FORMATION_MODES = ["odyssey", "tower", "faction-tower", "pvp"];
export const FORMATION_FACTIONS = ["Spades", "Diamonds", "Clubs", "Hearts", "Starglint"];
const STAGE_MODES = new Set(["tower", "faction-tower"]);

export function validateFormations(data, { heroIds, totemIds }) {
  const errors = [];
  const list = data?.formations;
  if (!Array.isArray(list)) return ["formations must be an array"];
  list.forEach((entry, index) => {
    const at = `formation #${index}`;
    const fail = (message) => errors.push(`${at}: ${message}`);
    if (!FORMATION_MODES.includes(entry.mode)) fail(`unknown mode "${entry.mode}"`);
    if (entry.mode === "faction-tower") {
      if (!FORMATION_FACTIONS.includes(entry.faction)) fail(`faction-tower needs a valid faction, got "${entry.faction}"`);
    } else if (entry.faction !== undefined) {
      fail("faction is only allowed for faction-tower");
    }
    if (entry.stage !== undefined && !STAGE_MODES.has(entry.mode)) fail("stage is only allowed for tower and faction-tower");
    if (!totemIds.has(entry.totem)) fail(`unknown totem "${entry.totem}"`);
    if (!Array.isArray(entry.heroes) || entry.heroes.length !== 5) {
      fail("needs exactly 5 heroes");
    } else {
      if (new Set(entry.heroes).size !== 5) fail("duplicate hero in formation");
      for (const id of entry.heroes) if (!heroIds.has(id)) fail(`unknown hero "${id}"`);
    }
  });
  return errors;
}
