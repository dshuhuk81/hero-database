// Banner list for /banners: every hero banner from the game data plus heroes that are known
// to come but have no banner yet. Status (running/upcoming/ended) is derived in the browser.
import { globalEvents } from "./eventsGlobal";
import { summonSchedule, resolveScheduleEntry, type PullQuality } from "./summonSchedule";
import { siteIdForGameId } from "./heroReleases";
import heroReleaseData from "./generated/hero_releases.json";
import allHeroes from "./all_heroes_db.json";
import { heroes as ratedHeroes } from "./heroes/withRatings";

export interface BannerEntry {
  id: string;
  kind: "new" | "rerun";
  start: string | null;
  end: string | null;
  label: string;
  heroSiteId?: string;
  heroName?: string;
  faction?: string;
  heroClass?: string;
  role?: string;
  overall?: string;
  pullQuality?: PullQuality;
  order?: number;
  /** No banner in the game data yet; upcoming heroes without a client date have start null and show as unknown. */
  estimated: boolean;
}

const heroById = new Map(Object.values(allHeroes as Record<string, any>).map((hero) => [hero.id, hero]));
const ratingById = new Map((ratedHeroes as any[]).map((hero) => [hero.id, hero.ratings?.overall as string | undefined]));
const scheduleById = new Map(summonSchedule.map((entry) => [entry.id, entry]));

/** Reruns repeat a hero that already had a banner, so they carry no pull recommendation or order number. */
function heroFields(siteId: string, rerun = false) {
  const hero = heroById.get(siteId) ?? {};
  const entry = scheduleById.get(siteId);
  return {
    heroSiteId: siteId,
    heroName: entry?.displayName ?? hero.name ?? siteId,
    faction: hero.faction,
    heroClass: hero.class,
    role: hero.role,
    overall: ratingById.get(siteId),
    pullQuality: rerun ? undefined : entry?.pullQuality,
    order: rerun ? undefined : entry?.order,
  };
}

// Gods (game ids 5xxx) get no card push banner; they are released through a featured event instead.
// Sea War carries the hero id, Golden Eye does not and is matched to the god whose Global release is its start day.
const GOD_RELEASE_SERIES = new Set(["seawar", "active_gem_creation"]);
const isGod = (gameId: number) => gameId >= 5000 && gameId < 6000;

function releaseHeroGameId(event: { series: string; start: string; heroGameId?: number }): number | undefined {
  if (event.heroGameId !== undefined) return event.heroGameId;
  const gods = heroReleaseData.heroes.filter((hero) => isGod(hero.gameId) && hero.globalRelease === event.start);
  return gods.length === 1 ? gods[0].gameId : undefined;
}

function isBannerEvent(event: { category: string; series: string }): boolean {
  return event.category === "banners" || GOD_RELEASE_SERIES.has(event.series);
}

export function buildBanners(today = new Date().toISOString().slice(0, 10)): BannerEntry[] {
  const banners: BannerEntry[] = [];
  const bannedHeroes = new Set<string>();

  for (const event of globalEvents.filter(isBannerEvent)) {
    const gameId = releaseHeroGameId(event);
    // A god release event without a matching god is not a banner.
    if (gameId === undefined && event.category !== "banners") continue;
    if (gameId !== undefined && event.category !== "banners" && !isGod(gameId)) continue;
    const siteId = gameId === undefined ? undefined : siteIdForGameId(gameId);
    // Only a first banner makes a hero "announced"; reruns repeat heroes that already came.
    if (siteId && event.series !== "rerun_card_push") bannedHeroes.add(siteId);
    banners.push({
      id: String(event.id),
      kind: event.series === "rerun_card_push" ? "rerun" : "new",
      start: event.start,
      end: event.end,
      label: event.label,
      estimated: false,
      ...(siteId ? heroFields(siteId, event.series === "rerun_card_push") : {}),
    });
  }

  for (const entry of summonSchedule) {
    if (bannedHeroes.has(entry.id)) continue;
    const resolved = resolveScheduleEntry(entry, today);
    if (resolved.status !== "upcoming") continue;
    banners.push({
      id: `upcoming-${entry.id}`,
      kind: "new",
      // Only a client date is shown. Guesses and event-derived dates leave the banner undated ("unknown"), which sorts last.
      start: resolved.dateSource === "client" ? resolved.date : null,
      end: null,
      label: entry.displayName ?? (heroById.get(entry.id)?.name ?? entry.id),
      estimated: false,
      ...heroFields(entry.id),
    });
  }
  return banners;
}
