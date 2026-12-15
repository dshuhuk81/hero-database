import { readFileSync } from "node:fs";
import { validateFormations } from "./lib/formations.mjs";

const read = (path) => JSON.parse(readFileSync(new URL(path, import.meta.url), "utf8"));
const data = read("../src/data/formations.json");
const heroIds = new Set(Object.keys(read("../src/data/all_heroes_db.json")));
const totemIds = new Set(read("../src/data/totems.json").totems.map((totem) => totem.id));

const errors = validateFormations(data, { heroIds, totemIds });
if (errors.length) {
  console.error(errors.join("\n"));
  process.exit(1);
}
console.log(`formations ok: ${data.formations.length} formations`);
