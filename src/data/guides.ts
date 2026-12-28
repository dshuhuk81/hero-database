// SINGLE SOURCE OF TRUTH for the deep-dive hero guide index.
// The /guides landing page renders its card grid from this array.
// Adding a new guide = create src/pages/guides/{id}.astro + add one entry here.
// System guides (no hero) set `image` instead of `heroId`.

export interface GuideEntry {
  /** Hero id - matches all_heroes_db key and R2 card image name. Omit for system guides. */
  heroId?: string;
  /** Card image path for system guides (used when heroId is not set). */
  image?: string;
  /** Hide from the production guide index. */
  localOnly?: boolean;
  href: string;
  /** Card headline, e.g. "Nut - Goddess of the Sky". */
  title: string;
  /** YYYY-MM-DD of last content update. */
  updated?: string;
}

/** Newest guide first - drives display order on /guides. */
export const guides: GuideEntry[] = [
  {
    heroId: "pandora",
    href: "/guides/pandora",
    title: "Pandora",
    updated: "2026-12-28",
  },
  {
    heroId: "venus",
    href: "/guides/venus",
    title: "Venus",
    updated: "2026-12-14",
  },
  {
    heroId: "chaos",
    href: "/guides/chaos",
    title: "Chaos",
    updated: "2026-12-01",
    localOnly: false,
  },
  {
    heroId: "ananke",
    href: "/guides/ananke",
    title: "Ananke",
    updated: "2026-11-17",
  },
  {
    href: "/guides/goldeneye",
    image: "/images/guides/goldeneye/banner.webp",
    title: "Goldeneye - Event Guide",
    updated: "2026-11-02",
  },
  {
    heroId: "nidhogg",
    href: "/guides/nidhogg",
    title: "Nidhogg",
    updated: "2026-11-02",
  },
  {
    heroId: "charon",
    href: "/guides/charon",
    title: "Charon",
    updated: "2026-10-30",
  },
  {
    heroId: "yaoji",
    href: "/guides/yaoji",
    title: "Yaoji",
    updated: "2026-10-14",
  },
  {
    heroId: "mazu",
    href: "/guides/mazu",
    title: "Mazu",
    updated: "2026-09-30",
  },
  {
    heroId: "gaiya",
    href: "/guides/gaiya",
    title: "Gaiya",
    updated: "2026-09-29",
  },
  {
    href: "/guides/infinite-labyrinth",
    image: "/images/guides/infinite-labyrinth/A_UI_BagBattle_Background_Chapter_Bg.webp",
    title: "Infinite Labyrinth - System Guide",
    updated: "2026-09-18",
  },
  {
    heroId: "zaojun",
    href: "/guides/zaojun",
    title: "Zaojun",
    updated: "2026-09-16",
  },
  {
    heroId: "hebo",
    href: "/guides/hebo",
    title: "Hebo",
    updated: "2026-08-17",
  },
  {
    heroId: "heket",
    href: "/guides/heket",
    title: "Heqet",
    updated: "2026-08-19",
  },
  {
    heroId: "audhumla",
    href: "/guides/audhumla",
    title: "Audhumla",
    updated: "2026-07-28",
  },
  {
    heroId: "hades",
    href: "/guides/hades",
    title: "Hades",
    updated: "2026-07-27",
  },
  {
    heroId: "idunn",
    href: "/guides/idunn",
    title: "Idunn"
  },
  {
    href: "/guides/divine-throne",
    image: "https://pub-e35e94828bf347ca93c3d2c6a50d06f6.r2.dev/bg_neutral.webp",
    title: "Divine Throne - System Guide",
  },
  {
    heroId: "nephtys",
    href: "/guides/nephtys",
    title: "Nephtys"
  },
  {
    heroId: "xuannv",
    href: "/guides/xuannv",
    title: "Xuannv"
  },
  {
    heroId: "nut",
    href: "/guides/nut",
    title: "Nut"
    },
];
