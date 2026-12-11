// KR-client events for /kr/events (labels, families and hero names in Korean, from the client).
// Exported by export_events.py --region kr and imported with `npm run import:game-data`;
// do not edit src/data/generated/ by hand.
import eventData from "./generated/events.kr.json";
import type { GlobalEvent } from "./eventsGlobal";

export const krEventsMeta = {
  client: eventData.client,
  generated: eventData.generatedAt,
};

export const krEvents: GlobalEvent[] = eventData.events as GlobalEvent[];
