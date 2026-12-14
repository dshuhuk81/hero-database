// Team Boss rotation for the /team-boss page. Source: src/data/generated/team_boss.global.json
// (export_team_boss.py, validated by npm run import:game-data). Boss ids are hero game ids.
import teamBossData from "./generated/team_boss.global.json";
import allHeroes from "./all_heroes_db.json";
import gameIdMapping from "./game_id_mapping.json";
import { heroThumbUrl } from "../utils/heroThumb";

export interface TeamBossHero {
  siteId: string;
  name: string;
  faction: string;
  role: string;
  thumb: string | null;
  /** Hero detail page exists (released heroes only). */
  linked: boolean;
}

export interface TeamBossDay {
  day: number;
  /** YYYY-MM-DD of this day (phase start + day - 1). */
  date: string | null;
  boss: TeamBossHero | null;
  bossGameId: number;
  /** Faction names the daily effect applies to, as the client names them. */
  factions: string[];
  /** Client text of the effect, e.g. "Allied Diamonds and Star Suit Theocracy +300". */
  effectText: string;
  /** Theocracy bonus parsed from the client text, null when it cannot be read. */
  bonus: number | null;
  base: { level: number; evolution: number; exclusiveEquipLevel: number } | null;
  cannotDie: boolean;
  noShield: boolean;
  /** Rows of [damage threshold, ATK gain, armor gain, magic resist gain] for selected berserk levels. */
  berserk: { level: number; damage: number; atk: number; armor: number; magicResist: number }[];
  berserkLevels: number;
  boosted: TeamBossHero[];
}

export interface TeamBossPhase {
  phase: number;
  start: string | null;
  end: string | null;
  days: TeamBossDay[];
}

const SHOWN_LEVELS = [1, 10, 20, 30, 40, 50, 60, 70, 80, 89];

const siteIdByGameId = new Map(
  Object.entries(gameIdMapping as Record<string, { game_hero_id: number | null; alias_of?: string }>)
    .filter(([, entry]) => entry.game_hero_id && !entry.alias_of)
    .map(([siteId, entry]) => [entry.game_hero_id as number, siteId]),
);

type HeroRecord = { name: string; faction?: string; role?: string; release?: boolean };
const heroes = allHeroes as unknown as Record<string, HeroRecord>;

// The client names the fifth faction "Starglint" in its texts; the hero data uses the same name.
function toHero(siteId: string, gameId: number): TeamBossHero {
  const hero = heroes[siteId];
  return {
    siteId,
    name: hero.name,
    faction: hero.faction ?? "",
    role: hero.role ?? "",
    thumb: heroThumbUrl(gameId),
    linked: hero.release !== false,
  };
}

function bossHero(gameId: number): TeamBossHero | null {
  const siteId = siteIdByGameId.get(gameId);
  return siteId && heroes[siteId] ? toHero(siteId, gameId) : null;
}

const releasedByFaction = new Map<string, TeamBossHero[]>();
for (const [gameId, siteId] of siteIdByGameId) {
  const hero = heroes[siteId];
  if (!hero || hero.release === false || !hero.faction) continue;
  const list = releasedByFaction.get(hero.faction) ?? [];
  list.push(toHero(siteId, gameId));
  releasedByFaction.set(hero.faction, list);
}
for (const list of releasedByFaction.values()) list.sort((a, b) => a.name.localeCompare(b.name));

function addDays(date: string, days: number): string {
  const value = new Date(`${date}T00:00:00Z`);
  value.setUTCDate(value.getUTCDate() + days);
  return value.toISOString().slice(0, 10);
}

type RawDay = (typeof teamBossData.phases)[number]["days"][number];

function buildDay(raw: RawDay, start: string | null): TeamBossDay {
  const text = raw.effect?.text ?? "";
  const factions = (raw.effect?.races ?? []) as string[];
  const bonus = /\+(\d+)/.exec(text);
  const rows = raw.berserk as number[][];
  const boss = raw.boss as null | { level: number; evolution: number; exclusiveEquipLevel: number; buffTypes?: string[] };
  const boosted = factions.flatMap((faction) => releasedByFaction.get(faction) ?? []);
  return {
    day: raw.day,
    date: start ? addDays(start, raw.day - 1) : null,
    boss: bossHero(raw.bossGameId),
    bossGameId: raw.bossGameId,
    factions,
    effectText: text,
    bonus: bonus ? Number(bonus[1]) : null,
    base: boss ? { level: boss.level, evolution: boss.evolution, exclusiveEquipLevel: boss.exclusiveEquipLevel } : null,
    cannotDie: Boolean(boss?.buffTypes?.includes("NoDeath")),
    noShield: Boolean(boss?.buffTypes?.includes("NoShield")),
    berserk: SHOWN_LEVELS.filter((level) => rows[level - 1]).map((level) => {
      const [damage, atk, armor, magicResist] = rows[level - 1];
      return { level, damage, atk, armor, magicResist };
    }),
    berserkLevels: rows.length,
    boosted,
  };
}

export const teamBossPhases: TeamBossPhase[] = teamBossData.phases.map((phase) => ({
  phase: phase.phase,
  start: phase.start,
  end: phase.end,
  days: phase.days.map((day) => buildDay(day, phase.start)),
}));

export const teamBossMeta = {
  generated: teamBossData.generatedAt,
  playerCount: teamBossData.teamPlayerNum ?? 4,
  berserkTitle: teamBossData.berserkText.title ?? "Berserk",
  berserkDesc: teamBossData.berserkText.desc ?? "",
};
