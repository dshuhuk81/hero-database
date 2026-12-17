// FAQ and attribute data layer. faq.json holds the answers, attributes.json the attribute pages.
// Every surface (FAQ page, hero pages, attribute pages) reads through here so tags resolve the same way.
import faqData from "./faq.json";
import attributeData from "./attributes.json";

export interface FaqEntry {
  id: string;
  question: string;
  short: string;
  body: string[];
  formula?: string;
  example: string | null;
  limits: string[];
  related?: { href: string; label: string }[];
  /** Show on every hero page, after the hero's own questions. */
  onHeroPages?: boolean;
  sources: { file: string; ref: string }[];
  confidence: "code" | "tested" | "unclear";
  tags: { heroes: string[]; attributes: string[]; systems: string[] };
  updated: string;
}

export interface AttributeEntry {
  slug: string;
  name: string;
  group: string;
  ingame: string | null;
  short: string;
  formula: string | null;
  example: string | null;
  cap: string | null;
  notes: string[];
}

export const faqEntries = faqData.entries as FaqEntry[];
export const confidenceLabels = faqData.meta.confidence as Record<string, { label: string; hint: string }>;
export const attributes = attributeData.attributes as AttributeEntry[];

const attributeBySlug = new Map(attributes.map((entry) => [entry.slug, entry]));
export const getAttribute = (slug: string) => attributeBySlug.get(slug);

const titleCase = (slug: string) =>
  slug.split("-").map((part) => part.charAt(0).toUpperCase() + part.slice(1)).join(" ");

/** Display name for a tag slug. Heroes are resolved by the caller through `heroNames`. */
export function topicLabel(slug: string, heroNames: Record<string, string> = {}): string {
  return heroNames[slug] ?? attributeBySlug.get(slug)?.name ?? titleCase(slug);
}

export const topicsOf = (entry: FaqEntry) => [
  ...entry.tags.heroes,
  ...entry.tags.attributes,
  ...entry.tags.systems,
];

/**
 * Questions for a hero page, in this order: the hero's own, those tagged with an attribute the
 * hero's skills use (`attributeSlugs`), then the ones marked for every hero page.
 */
export const entriesForHero = (heroId: string, attributeSlugs: string[] = []) => {
  const own = faqEntries.filter((entry) => entry.tags.heroes.includes(heroId));
  const rest = faqEntries.filter((entry) => !own.includes(entry));
  const related = rest.filter((entry) => !entry.onHeroPages && entry.tags.attributes.some((slug) => attributeSlugs.includes(slug)));
  const general = rest.filter((entry) => entry.onHeroPages);
  return [...own, ...related, ...general];
};
export const entriesForAttribute = (slug: string) => faqEntries.filter((entry) => entry.tags.attributes.includes(slug));

export interface RelevantAttribute {
  slug: string;
  reason: string;
}

/**
 * Attributes that act on a hero's skills, derived from the skill text and damage type the site
 * already shows. Only positives are listed: a hero without an entry here is not claimed to lack
 * the effect.
 */
export function relevantAttributes(hero: { skills?: { description?: string; damageType?: string | null; isUltimate?: boolean }[] }): RelevantAttribute[] {
  const found = new Map<string, string>();
  const add = (slug: string, reason: string) => {
    if (!found.has(slug)) found.set(slug, reason);
  };

  for (const skill of hero.skills ?? []) {
    const text = skill.description ?? "";
    const type = (skill.damageType ?? "").toLowerCase();
    const damaging = type === "physical" || type === "magical" || type === "magic";

    if (type === "magical" || type === "magic") add("m-dmg-bonus", "Magical damage");
    if (type === "physical") add("p-dmg-bonus", "Physical damage");
    if (damaging && skill.isUltimate) add("ultimate-power", "Ultimate damage");
    if (damaging && !skill.isUltimate) add("normal-skill-power", "Normal skill damage");
    if (/\bshield/i.test(text)) add("shield-effectiveness", "Shields");
    if (/(restores?|heals?)[^.]*\bHP\b|\bhealing\b/i.test(text)) {
      add("healing-effectiveness", "Healing");
      add("recharge-effectiveness", "Healing received");
    }
    if (/lifesteal/i.test(text)) add("lifesteal-effectiveness", "Lifesteal");
  }

  return [...found].map(([slug, reason]) => ({ slug, reason }));
}
