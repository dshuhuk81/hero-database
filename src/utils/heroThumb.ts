// 96px hero thumbnail on R2 for a client game id (via game_id_mapping.json); null when the hero
// has no site page. Used by the event boards (/events, /kr/events).
import gameIdMapping from "../data/game_id_mapping.json";

const R2_BASE = "https://pub-e35e94828bf347ca93c3d2c6a50d06f6.r2.dev";
const HERO_IMAGE_VERSION = "2026-10-28-cutouts";

const siteIdByGameId = new Map(
  Object.entries(gameIdMapping as Record<string, { game_hero_id: number | null; alias_of?: string }>)
    .filter(([, entry]) => entry.game_hero_id && !entry.alias_of)
    .map(([siteId, entry]) => [entry.game_hero_id as number, siteId]),
);

export function heroThumbUrl(gameId?: number): string | null {
  const siteId = gameId === undefined ? undefined : siteIdByGameId.get(gameId);
  return siteId ? `${R2_BASE}/heroes/thumbs/${encodeURIComponent(siteId)}-96.webp?v=${HERO_IMAGE_VERSION}` : null;
}
