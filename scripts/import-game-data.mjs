// Imports the game data the Android agent exports and validates it.
//   npm run import:game-data [-- --from <dir>]
// Reads hero_releases.json and events.global.json from <dir> (default: the android repo's
// out/site_data) and writes them to src/data/generated/. events.kr.json (KR client) and team_boss.global.json are optional. Exits 1 without writing on errors.
import { existsSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { join, dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { applyFirstSeen, validateBosses, validateEventRewards, validateEvents, validateHeroReleases, validateOdyssey, validateTeamBoss } from "./lib/game-data.mjs";

const ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");
const fromIndex = process.argv.indexOf("--from");
const FROM = resolve(fromIndex > -1 ? process.argv[fromIndex + 1] : join(ROOT, "../android/out/site_data"));
const OUT = join(ROOT, "src/data/generated");
const FILES = ["hero_releases.json", "events.global.json"];

const read = (file) => JSON.parse(readFileSync(join(FROM, file), "utf-8"));
for (const file of FILES) {
  if (!existsSync(join(FROM, file))) {
    console.error(`Missing ${join(FROM, file)}`);
    process.exit(1);
  }
}

const mapping = JSON.parse(readFileSync(join(ROOT, "src/data/game_id_mapping.json"), "utf-8"));
const knownGameIds = new Set(
  Object.values(mapping).filter((entry) => entry.game_hero_id && !entry.alias_of).map((entry) => entry.game_hero_id),
);

const heroes = read("hero_releases.json");
const events = read("events.global.json");
// Optional: odyssey.global.json (quests, rewards, unlocks) from export_odyssey.py.
const ODYSSEY = "odyssey.global.json";
const odyssey = existsSync(join(FROM, ODYSSEY)) ? read(ODYSSEY) : null;
// Optional: bosses.global.json (boss rewards) from export_bosses.py.
const BOSSES = "bosses.global.json";
const bosses = existsSync(join(FROM, BOSSES)) ? read(BOSSES) : null;
// Optional: team_boss.global.json (Team Boss rotation, daily effects, berserk ladder) from export_team_boss.py.
const TEAM_BOSS = "team_boss.global.json";
const teamBoss = existsSync(join(FROM, TEAM_BOSS)) ? read(TEAM_BOSS) : null;
// Optional: event_rewards.global.json (leaderboard rewards) from export_event_rewards.py.
const EVENT_REWARDS = "event_rewards.global.json";
const eventRewards = existsSync(join(FROM, EVENT_REWARDS)) ? read(EVENT_REWARDS) : null;
// Optional: events.kr.json (KR client events, Korean labels) from export_events.py --region kr, for /kr/events.
const KR_EVENTS = "events.kr.json";
const krEvents = existsSync(join(FROM, KR_EVENTS)) ? read(KR_EVENTS) : null;
const heroErrors = validateHeroReleases(heroes);
const { errors: eventErrors, warnings } = validateEvents(events, knownGameIds);
const odysseyResult = odyssey ? validateOdyssey(odyssey) : { errors: [], warnings: [] };
const bossResult = bosses ? validateBosses(bosses) : { errors: [], warnings: [] };
const teamBossResult = teamBoss
  ? validateTeamBoss(teamBoss, knownGameIds, new Set(events.events.map((event) => event.id)))
  : { errors: [], warnings: [] };
const rewardResult = eventRewards
  ? validateEventRewards(eventRewards, new Set(events.events.map((event) => event.id)))
  : { errors: [], warnings: [] };
const krResult = krEvents ? validateEvents(krEvents, knownGameIds) : { errors: [], warnings: [] };
const errors = [...heroErrors, ...eventErrors, ...rewardResult.errors, ...odysseyResult.errors, ...bossResult.errors, ...teamBossResult.errors, ...krResult.errors.map((error) => `kr ${error}`)];
// Per-quest/per-reward warnings would flood the log; the summary line from the validator is enough.
warnings.push(...odysseyResult.warnings.filter((warning) => warning.startsWith("odyssey:")));
warnings.push(...bossResult.warnings);
warnings.push(...teamBossResult.warnings);
warnings.push(...krResult.warnings.map((warning) => `kr ${warning}`));
warnings.push(...rewardResult.warnings.filter((warning) => !warning.endsWith("no matching event")));

for (const warning of warnings) console.warn(`warning: ${warning}`);
if (errors.length) {
  for (const error of errors) console.error(`error: ${error}`);
  console.error(`${errors.length} error(s), nothing written.`);
  process.exit(1);
}

// Events that are not in the committed file yet get "firstSeen"; the events page shows a "new" pill for a few days.
// Known events keep their date. Without a committed file (first import) nothing is flagged.
const committedEvents = (file) => (existsSync(join(OUT, file)) ? JSON.parse(readFileSync(join(OUT, file), "utf-8")).events : null);
const reportNew = (label, added) => {
  if (!added) return;
  for (const event of added) console.log(`new ${label}event: ${event.id} ${event.label} (${event.start} - ${event.end})`);
  console.log(`${added.length} new ${label}event(s)`);
};
const previousGlobal = committedEvents("events.global.json");
reportNew("", previousGlobal && applyFirstSeen(events, previousGlobal));
const previousKr = krEvents && committedEvents(KR_EVENTS);
if (krEvents) reportNew("KR ", previousKr && applyFirstSeen(krEvents, previousKr));

mkdirSync(OUT, { recursive: true });
for (const file of FILES) {
  const data = file === "events.global.json" ? events : read(file);
  writeFileSync(join(OUT, file), JSON.stringify(data, null, 2) + "\n");
}
if (krEvents) {
  writeFileSync(join(OUT, KR_EVENTS), JSON.stringify(krEvents, null, 2) + "\n");
  console.log(`Imported ${krEvents.events.length} KR events`);
}
if (odyssey) {
  writeFileSync(join(OUT, ODYSSEY), JSON.stringify(odyssey, null, 2) + "\n");
  const quests = odyssey.chains.reduce((sum, chain) => sum + chain.quests.length, 0);
  console.log(`Imported ${quests} odyssey quests and ${odyssey.unlocks.length} unlocks`);
}
if (bosses) {
  writeFileSync(join(OUT, BOSSES), JSON.stringify(bosses, null, 2) + "\n");
  console.log(`Imported rewards for ${bosses.bosses.length} boss entries and ${Object.keys(bosses.items).length} items`);
}
if (teamBoss) {
  // Compact: the berserk ladders are number arrays and would blow up when pretty-printed.
  writeFileSync(join(OUT, TEAM_BOSS), JSON.stringify(teamBoss) + "\n");
  console.log(`Imported ${teamBoss.phases.length} team boss phases`);
}
if (eventRewards) {
  writeFileSync(join(OUT, EVENT_REWARDS), JSON.stringify(eventRewards, null, 2) + "\n");
  console.log(`Imported rewards for ${Object.keys(eventRewards.events).length} events and ${Object.keys(eventRewards.items).length} items`);
}
console.log(`Imported ${heroes.heroes.length} heroes and ${events.events.length} events from ${FROM}`);
