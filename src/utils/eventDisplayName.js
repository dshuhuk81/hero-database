// Display names for game events. The collected data keeps the internal label; this only changes what the
// frontend shows. Mapping: src/data/eventDisplayNames.json, keyed by event `series`:
//   { "<series>": { "name": "Ingame name" | null, "byEventId": { "<id>": "Ingame name" } } }
// Suffixes after " · " (phase, hero) are kept, only the base name is replaced.

const SEPARATOR = " · ";

export function resolveEventLabel(event, mapping) {
  const entry = mapping?.[event.series];
  if (!entry) return event.label;
  const name = entry.byEventId?.[String(event.id)] ?? entry.name;
  if (typeof name !== "string" || !name.trim()) return event.label;
  const cut = event.label.indexOf(SEPARATOR);
  return cut === -1 ? name : `${name}${event.label.slice(cut)}`;
}

// Returns a list of problems: series missing from the export, malformed entries.
export function validateEventDisplayNames(mapping, events) {
  const errors = [];
  const series = new Set(events.map((event) => event.series));
  const ids = new Set(events.map((event) => String(event.id)));
  for (const [key, entry] of Object.entries(mapping)) {
    if (!series.has(key)) errors.push(`series "${key}" is not in the events export`);
    if (entry.name !== null && entry.name !== undefined && (typeof entry.name !== "string" || !entry.name.trim())) {
      errors.push(`series "${key}": name must be a non-empty string or null`);
    }
    for (const [id, value] of Object.entries(entry.byEventId ?? {})) {
      if (!ids.has(id)) errors.push(`series "${key}": event id ${id} is not in the events export`);
      if (typeof value !== "string" || !value.trim()) errors.push(`series "${key}": byEventId ${id} must be a non-empty string`);
    }
  }
  return errors;
}

// Series that have events but no name yet (informational).
export function unmappedSeries(mapping, events) {
  return [...new Set(events.map((event) => event.series))].filter((key) => !mapping[key]?.name);
}
