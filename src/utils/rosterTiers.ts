/**
 * Hero tiers (card colours) for the Roster Check. Names confirmed by the user: Elite is purple, Elite+ is purple
 * with a gold element at the top left, Epic is gold, turquoise cards are Exalted or Exalted+, then Mythic and Divine.
 * Rare and Rare+ (green, dark blue) are taken from the Hero Evolution page and not confirmed.
 */
import type { TierKey } from "./rosterRecognition";

export interface TierOption {
  key: string;
  label: string;
  /** Swatch colour for the chip (card background family). */
  color: string;
}

export const TIERS: TierOption[] = [
  { key: "green", label: "Rare", color: "#3f6b4f" },
  { key: "blue", label: "Rare+", color: "#3b5a9c" },
  { key: "purple", label: "Elite", color: "#6b3f86" },
  { key: "purplePlus", label: "Elite+", color: "#8b4fb0" },
  { key: "gold", label: "Epic", color: "#b8893e" },
  { key: "goldPlus", label: "Epic+", color: "#d9a64b" },
  { key: "red", label: "Legendary", color: "#a03a3a" },
  { key: "redPlus", label: "Legendary+", color: "#c9473f" },
  { key: "exalted", label: "Exalted", color: "#45bfc0" },
  { key: "exaltedPlus", label: "Exalted+", color: "#7fe0e0" },
  { key: "mythic", label: "Mythic", color: "#9fc3dc" },
  { key: "divine", label: "Divine", color: "#b9a8f0" },
];

/** Recognised colour family -> tier key (the "+" step is added when the gold element is present). */
export const DETECTED_TIER: Record<TierKey, string> = {
  green: "green",
  blue: "blue",
  teal: "exalted",
  purple: "purple",
  gold: "gold",
  red: "red",
  mythic: "mythic",
  divine: "divine",
};

/** Tiers whose "+" step is told apart by the gold element at the top left. */
export const PLUS_OF: Record<string, string> = { purple: "purplePlus", exalted: "exaltedPlus" };

/** Older saved key for the turquoise tier. */
const ALIASES: Record<string, string> = { bluePlus: "exalted" };

export function tierOption(key: string): TierOption {
  const k = ALIASES[key] ?? key;
  return TIERS.find((t) => t.key === k) ?? TIERS[0];
}

export function tierLabel(key: string, divine?: number): string {
  const base = tierOption(key).label;
  return key === "divine" && divine !== undefined ? `${base} ${divine}` : base;
}

/** The relic glyph changes at these levels; a card shows the glyph of the step it has reached. */
export const RELIC_LEVELS = [0, 1, 10, 20, 30] as const;

export function relicLabel(level: number): string {
  return level ? `Relic ${level}+` : "No relic";
}
