// Usage: node scripts/hero-guide/generate.mjs <heroId>... [--check] [--date YYYY-MM-DD]
// Writes src/data/guides/<heroId>.guide.json after the validator accepts it. With --check nothing is
// written; the exit code is 1 when a guide is invalid or differs from the committed file.
import { readFileSync, writeFileSync, existsSync } from "node:fs";
import { readdirSync } from "node:fs";
import { generateGuide } from "./generateGuide.mjs";
import { validateGuide } from "./validateGuide.mjs";

const root = new URL("../../", import.meta.url);
const read = (path) => JSON.parse(readFileSync(new URL(path, root), "utf8"));
const args = process.argv.slice(2);
const check = args.includes("--check");
const dateIndex = args.indexOf("--date");
const today = dateIndex >= 0 ? args[dateIndex + 1] : new Date().toISOString().slice(0, 10);
const heroIds = args.filter((a, i) => !a.startsWith("--") && args[i - 1] !== "--date");
if (!heroIds.length) { console.error("usage: generate.mjs <heroId>... [--check] [--date YYYY-MM-DD]"); process.exit(2); }

const snapshot = read("src/data/guides/knowledge-snapshot.json");
const heroRatings = read("src/data/ratings/hero-ratings.json");
const heroInvest = read("src/data/ratings/invest.json");
const allHeroes = readdirSync(new URL("src/data/heroes/", root)).filter((f) => f.endsWith(".json")).map((f) => read(`src/data/heroes/${f}`));
let failed = false;
for (const id of heroIds) {
  const hero = read(`src/data/heroes/${id}.json`);
  const outPath = `src/data/guides/${id}.guide.json`;
  const effectsPath = `src/data/guides/effects/${id}.effects.json`;
  const effects = existsSync(new URL(effectsPath, root)) ? read(effectsPath) : null;
  const ratings = { rating: heroRatings[id] ?? null, invest: heroInvest[id] ?? null };
  const guide = generateGuide({ hero, snapshot, date: today, effects, heroes: allHeroes, ratings });
  const { errors, warnings } = validateGuide(guide, { hero, snapshot, effects, ratings });
  for (const w of warnings) console.log(`${id}: warning ${w.code} ${w.id}: ${w.message}`);
  if (errors.length) {
    failed = true;
    for (const e of errors) console.error(`${id}: ${e.code} ${e.id}: ${e.message}`);
    continue;
  }
  // Keep the old date when nothing else changed, so unchanged guides stay byte-identical.
  if (existsSync(new URL(outPath, root))) {
    const previous = read(outPath);
    const same = JSON.stringify({ ...previous, meta: { ...previous.meta, generatedAt: "" } })
      === JSON.stringify({ ...guide, meta: { ...guide.meta, generatedAt: "" } });
    if (same) guide.meta.generatedAt = previous.meta.generatedAt;
    else if (check) { failed = true; console.error(`${id}: ${outPath} is out of date, run without --check`); continue; }
  } else if (check) { failed = true; console.error(`${id}: ${outPath} is missing`); continue; }
  if (!check) writeFileSync(new URL(outPath, root), JSON.stringify(guide, null, 2) + "\n");
  console.log(`${id}: ${check ? "up to date" : "written"} (${guide.maturity})`);
}
process.exit(failed ? 1 : 0);
