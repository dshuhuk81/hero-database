// Global-client events. The data is exported from the game client by the Android agent and
// imported with `npm run import:game-data`; do not edit src/data/generated/ by hand.
import eventData from "./generated/events.global.json";
import heroData from "./generated/hero_releases.json";
import displayNames from "./eventDisplayNames.json";
import { resolveEventLabel } from "../utils/eventDisplayName.js";

export type GlobalEventCategory = "banners" | "events" | "leaderboards" | "recurring" | "offers";

export interface GlobalEvent {
  id: number;
  /** Name shown in the frontend: the ingame name from eventDisplayNames.json, else the collected label. */
  label: string;
  /** Label as collected from the client export; internal, used for matching. */
  sourceLabel: string;
  family: string;
  series: string;
  start: string;
  end: string;
  category: GlobalEventCategory;
  /** Date the import first saw this event; the page shows a "new" pill for a few days. */
  firstSeen?: string;
  /** Game id of the featured hero, if any. */
  heroGameId?: number;
  /** Display name of the featured hero, resolved from heroGameId. */
  hero?: string;
  /** The label was derived from game data rather than taken from the Global UI. */
  derivedLabel?: boolean;
}

export const globalEventsMeta = {
  client: eventData.client,
  generated: eventData.generatedAt,
  source: "Global client configuration",
};

const heroNames = new Map(heroData.heroes.map((hero) => [hero.gameId, hero.name]));

export const globalEvents: GlobalEvent[] = (eventData.events as Omit<GlobalEvent, "sourceLabel">[]).map((event) => ({
  ...event,
  sourceLabel: event.label,
  label: resolveEventLabel(event, displayNames),
  hero: event.heroGameId === undefined ? undefined : (heroNames.get(event.heroGameId) ?? undefined),
}));
