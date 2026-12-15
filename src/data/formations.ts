// Formations (Totem + 5 heroes per game mode) for the /formations page.
// Source: src/data/formations.json, validated by scripts/validate-formations.mjs.
import formationsData from "./formations.json";
import allHeroes from "./all_heroes_db.json";
import totemsData from "./totems.json";
import { type LocalizedString } from "../i18n/helpers";
import { FORMATION_FACTIONS } from "../../scripts/lib/formations.mjs";

export type FormationMode = "odyssey" | "tower" | "faction-tower" | "pvp";

interface RawFormation {
  mode: FormationMode;
  faction?: string;
  stage?: string;
  totem: string;
  heroes: string[];
  note?: LocalizedString;
  order?: number;
}

export interface ResolvedFormation {
  mode: FormationMode;
  faction?: string;
  stage?: string;
  note?: LocalizedString;
  totem: { id: string; name: LocalizedString; image: string };
  heroes: { id: string; name: string; image: string }[];
}

export interface FormationTab {
  mode: FormationMode;
  items: ResolvedFormation[];
  /** Faction Tower only: one group per faction that has entries. */
  factions?: { faction: string; items: ResolvedFormation[] }[];
}

const R2 = "https://pub-e35e94828bf347ca93c3d2c6a50d06f6.r2.dev";
const MODE_ORDER: FormationMode[] = ["odyssey", "tower", "faction-tower", "pvp"];

const heroes = allHeroes as Record<string, { id: string; name: string }>;
const totems = new Map((totemsData.totems as { id: string; name: LocalizedString; image: string }[]).map((totem) => [totem.id, totem]));

function resolve(raw: RawFormation): ResolvedFormation | null {
  const totem = totems.get(raw.totem);
  const lineup = raw.heroes.map((id) => heroes[id]);
  if (!totem || lineup.some((hero) => !hero)) return null;
  return {
    mode: raw.mode,
    faction: raw.faction,
    stage: raw.stage,
    note: raw.note,
    totem: { id: totem.id, name: totem.name, image: totem.image },
    heroes: lineup.map((hero) => ({ id: hero.id, name: hero.name, image: `${R2}/heroes/cards/${hero.id}-240.webp` })),
  };
}

const sorted = (formationsData.formations as RawFormation[])
  .map((raw, index) => ({ raw, index }))
  .sort((a, b) => (a.raw.order ?? 1000) - (b.raw.order ?? 1000) || a.index - b.index)
  .map(({ raw }) => resolve(raw))
  .filter((item): item is ResolvedFormation => item !== null);

/** Only modes with entries, in display order. */
export const formationTabs: FormationTab[] = MODE_ORDER.flatMap((mode): FormationTab[] => {
  const items = sorted.filter((item) => item.mode === mode);
  if (!items.length) return [];
  if (mode !== "faction-tower") return [{ mode, items }];
  const factions = (FORMATION_FACTIONS as string[])
    .map((faction) => ({ faction, items: items.filter((item) => item.faction === faction) }))
    .filter((group) => group.items.length);
  return [{ mode, items, factions }];
});
