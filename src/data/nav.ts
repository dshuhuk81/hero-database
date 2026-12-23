// SINGLE SOURCE OF TRUTH for site navigation.
//
// Both the index.astro teaser grid and the Sidebar.astro rail / mobile bar are
// derived from this one array. Add, remove or reorder an entry here and BOTH
// surfaces update automatically - never edit nav in two places again.
//
// Rules:
//  - Array order drives display order on BOTH surfaces. On the sidebar, items
//    are bucketed by `group` (see navGroupOrder) but keep this array's
//    relative order within each bucket. The teaser grid shows every entry with
//    `teaser: true` in this array's order.
//  - `label` is the only label. The teaser shows it as the card headline; the
//    sidebar uses it for the rail, the group flyouts and the mobile/more-sheet.
//  - Sidebar: `pinned` entries are direct rail links; every other entry lives in
//    its group's flyout panel (icon + label + description). `home` and `meta`
//    entries are always direct links.
//  - `badge` is rendered ONLY on the index teaser, never on the sidebar.
//  - `icon` is the inner SVG markup (24x24 viewBox, stroke-based, Lucide-style).

import { type LocalizedString } from "../i18n/helpers";
import { entriesByGroup, navGroupOrder } from "./navGroups.js";

export type NavGroup = "home" | "heroes" | "whatson" | "tools" | "learn" | "meta";

/** Section headings. `home` and `meta` are unlabelled. */
export const navGroupLabels: Record<NavGroup, LocalizedString | undefined> = {
  home: undefined,
  heroes: { en: "Heroes & Gear", de: "Helden & Ausrüstung", es: "Héroes y equipo", ru: "Герои и снаряжение", zh: "英雄与装备" },
  whatson: { en: "What's on", de: "Aktuelles", es: "Novedades", ru: "Актуальное", zh: "当前动态" },
  tools: { en: "Tools", de: "Werkzeuge", es: "Herramientas", ru: "Инструменты", zh: "工具" },
  learn: { en: "Guides & Tips", de: "Guides & Tipps", es: "Guías y consejos", ru: "Гайды и советы", zh: "攻略与技巧" },
  meta: undefined,
};

export { entriesByGroup, navGroupOrder };

/** Sidebar trigger icon per labelled group (inner SVG markup, 24x24, stroke-based). */
export const navGroupIcons: Partial<Record<NavGroup, string>> = {
  heroes: `<path d="M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z"/><path d="M9 12l2 2 4-4"/>`,
  whatson: `<rect x="3" y="4" width="18" height="17" rx="2"/><path d="M16 2v4M8 2v4M3 10h18"/><circle cx="12" cy="15.5" r="2"/>`,
  tools: `<path d="M14.7 6.3a1 1 0 0 0 0 1.4l1.6 1.6a1 1 0 0 0 1.4 0l3.77-3.77a6 6 0 0 1-7.94 7.94l-6.91 6.91a2.12 2.12 0 0 1-3-3l6.91-6.91a6 6 0 0 1 7.94-7.94l-3.76 3.76z"/>`,
  learn: `<path d="M9 18h6M10 22h4"/><path d="M12 2a7 7 0 0 0-4 12.7c.6.5 1 1.2 1 2V18h6v-1.3c0-.8.4-1.5 1-2A7 7 0 0 0 12 2z"/>`,
};

/** Optional "see everything" link at the bottom of a sidebar flyout. */
export const navGroupHubs: Partial<Record<NavGroup, { href: string; label: LocalizedString }>> = {
  heroes: { href: "/heroes", label: { en: "All heroes", de: "Alle Helden", es: "Todos los héroes", ru: "Все герои", zh: "全部英雄" } },
  learn: { href: "/guides", label: { en: "All guides", de: "Alle Guides", es: "Todas las guías", ru: "Все гайды", zh: "全部攻略" } },
};

export interface NavEntry {
  /** Display label. Teaser headline + sidebar tooltip/mobile text. */
  label: string;
  href: string;
  /** Inner SVG markup for a 24x24 stroke icon. */
  icon: string;
  /** Navigation section; see navGroupOrder for the display order. */
  group: NavGroup;
  /** Show this entry as a card on the index.astro teaser grid. */
  teaser?: boolean;
  /** Pin this entry to the mobile bottom bar (max 4). Others go to the More sheet. */
  mobile?: boolean;
  /** Show this entry as a direct top-level link in the sidebar rail instead of inside its group flyout. */
  pinned?: boolean;
  /** Show this entry in the sidebar rail / mobile bar / more-sheet. Defaults to true. Set false for entries only reachable via another hub page. */
  sidebar?: boolean;
  /** Teaser card sub-text. Only used when `teaser` is true. */
  description?: LocalizedString;
  /** Teaser-only badge. Never shown on the sidebar. `until` (YYYY-MM-DD) hides the badge after that date at build time. */
  badge?: { text: LocalizedString; color?: string; until?: string };
  /** Marks the destination as under maintenance (disables the link). */
  status?: { type: "maintenance"; tooltip?: string };
}

export const defaultMaintenanceTooltip = "currently under maintenance";

export const navEntries: NavEntry[] = [
  {
    label: "Home",
    href: "/",
    pinned: true,
    group: "home",
    mobile: true,
    icon: `<path d="M3 10.5L12 3l9 7.5V20a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z"/>`,
  },
  {
    label: "Boss Encounters",
    href: "/bosses",
    group: "learn",
    description: {
      en: "Boss counters & recommended team comps",
      de: "Boss-Gegner und empfohlene Teamzusammenstellungen",
      es: "Jefes y composiciones de equipo recomendadas",
      ru: "Боссы и рекомендуемые составы команд",
      zh: "Boss 克制思路与推荐阵容",
    },
    icon: `<circle cx="9" cy="12" r="1"/><circle cx="15" cy="12" r="1"/><path d="M8 20v-4a8 8 0 1 1 8 0v4"/><path d="M12 20v-2"/><path d="M8 20h8"/>`,
  },
  {
    label: "Goldeneye Event",
    href: "/guides/goldeneye",
    group: "learn",
    teaser: true,
    description: {
      en: "Artifact crafting, arena rooms, building upgrades and the best event strategy",
      de: "Artefakt-Crafting, Arena-Räume, Gebäude-Upgrades und die beste Event-Strategie",
      es: "Creación de artefactos, salas de arena, mejoras de edificios y la mejor estrategia",
      ru: "Создание артефактов, арены, улучшения построек и лучшая стратегия события",
      zh: "宝具制作、竞技场房间、建筑升级与最佳活动策略",
    },
    badge: { text: { en: "New", de: "Neu", es: "Nuevo", ru: "Новое", zh: "新" }, color: "var(--accent-new)", until: "2026-11-14" },
    icon: `<path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7-10-7-10-7z"/><circle cx="12" cy="12" r="3"/>`,
  },
  {
    label: "Divine Throne",
    href: "/guides/divine-throne",
    group: "learn",
    teaser: true,
    description: {
      en: "New Divine Throne system - unlocks, Ether upgrades and first-wave heroes",
      de: "Neues Divine-Throne-System - Freischaltung, Ether-Upgrades und erste Heldenwelle",
      es: "Nuevo sistema Divine Throne: desbloqueos, mejoras de Ether y primeros héroes",
      ru: "Новая система Divine Throne: открытие, улучшения Ether и первая волна героев",
      zh: "全新神王宝座系统——解锁条件、以太升级与首批英雄",
    },
    badge: { text: { en: "New", de: "Neu", es: "Nuevo", ru: "Новое", zh: "新" }, color: "var(--accent-new)", until: "2026-08-01" },
    icon: `<path d="M8.5 5.5c1.2-1.5 5.8-1.5 7 0"/><path d="M12 1.5v1.25M6.5 3l1 1M17.5 3l-1 1"/><path d="M8 9.5c0-1.4 1-2.5 2.3-2.5h3.4C15 7 16 8.1 16 9.5V16H8z"/><path d="M8 13H6.5A1.5 1.5 0 0 0 5 14.5V17h3M16 13h1.5a1.5 1.5 0 0 1 1.5 1.5V17h-3"/><path d="M7 17v4M17 17v4M7 19h10"/>`,
  },
  {
    label: "Hallowed Arklash",
    href: "/guides/hallowed-arklash",
    group: "learn",
    description: {
      en: "Ship upgrades, talents, combat rules, rankings and rewards",
      de: "Schiffsausbau, Talente, Kampfregeln, Rankings und Belohnungen",
      es: "Mejoras del barco, talentos, combate, clasificaciones y recompensas",
      ru: "Улучшения корабля, таланты, правила боя, рейтинги и награды",
      zh: "战船升级、天赋、战斗规则、排行榜与奖励",
    },
    icon: `<path d="M3 15.5h18l-2.5 4H6z"/><path d="M7 15.5V9h9v6.5M10 9V4l5 3-5 2z"/><path d="M4 22c1.5-1 3-1 4.5 0s3 1 4.5 0 3-1 4.5 0"/>`,
  },
  {
    label: "Infinite Labyrinth",
    href: "/guides/infinite-labyrinth",
    group: "learn",
    teaser: true,
    description: {
      en: "Chapters, Temporal Relics, teams, rewards and merge-board strategy",
      de: "Kapitel, Temporal Relics, Teams, Belohnungen und Merge-Board-Strategie",
      es: "Capítulos, Reliquias Temporales, equipos, recompensas y estrategia de fusión",
      ru: "Главы, временные реликвии, команды, награды и стратегия объединения",
      zh: "章节、时序遗物、阵容、奖励与合成策略",
    },
    badge: { text: { en: "New", de: "Neu", es: "Nuevo", ru: "Новое", zh: "新" }, color: "var(--accent-new)", until: "2026-10-18" },
    icon: `<path d="M4 4h16v16H4zM8 4v12h8V8H8v4h4"/><circle cx="12" cy="12" r="1" fill="currentColor" stroke="none"/>`,
  },
  {
    label: "Timed Challenge",
    href: "/guides/timed-challenge",
    group: "learn",
    teaser: true,
    description: {
      en: "Campaign stages & event team guides",
      de: "Kampagnenstufen und Event-Teamguides",
      es: "Etapas de campaña y guías de equipos para eventos",
      ru: "Этапы кампании и гайды по командам для событий",
      zh: "战役关卡与活动队伍攻略",
    },
    icon: `<circle cx="12" cy="13" r="8"/><path d="M12 9v4l2.5 2.5M9.5 2h5M12 2v3"/>`,
  },
  {
    label: "Guides",
    href: "/guides",
    pinned: true,
    group: "learn",
    mobile: true,
    teaser: true,
    description: {
      en: "Hero and Game Mode specific guides.",
      de: "Helden- und spielmodus-spezifische Guides.",
      es: "Guías específicas de héroes y modos de juego.",
      ru: "Гайды по героям и игровым режимам.",
      zh: "英雄与玩法专属攻略。",
    },
    badge: { text: { en: "New", de: "Neu", es: "Nuevo", ru: "Новое", zh: "新" }, color: "var(--accent-new)", until: "2026-08-01" },
    icon: `<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>`,
  },
  {
    label: "Hero List",
    href: "/heroes",
    pinned: true,
    group: "heroes",
    mobile: true,
    teaser: true,
    description: {
      en: "Browse all heroes with stats & ratings",
      de: "Alle Helden mit Werten und Bewertungen durchsuchen",
      es: "Explora todos los héroes con estadísticas y valoraciones",
      ru: "Просматривайте всех героев с характеристиками и рейтингами",
      zh: "浏览全部英雄的属性与评分",
    },
    badge: { text: { en: "Updated", de: "Aktualisiert", es: "Actualizado", ru: "Обновлено", zh: "已更新" }, color: "var(--accent-purple)", until: "2026-08-01" },
    icon: `<path d="M14.5 17.5L3 6V3h3l11.5 11.5"/><path d="M13 19l6-6"/><path d="M16 16l4 4"/><path d="M19.5 6.5L21 3l-3.5 1.5"/><path d="M9.5 17.5L21 6V3h-3L6.5 14.5"/><path d="M11 19l-6-6"/><path d="M8 16l-4 4"/><path d="M4.5 6.5L3 3l3.5 1.5"/>`,
  },
  {
    label: "Hero Stats",
    href: "/hero-stats",
    group: "heroes",
    mobile: true,
    teaser: true,
    description: {
      en: "Compare all heroes with their stats",
      de: "Alle Helden mit ihren Werten vergleichen",
      es: "Compara a todos los héroes con sus estadísticas",
      ru: "Сравните всех героев по характеристикам",
      zh: "对比全部英雄的属性数据",
    },
    icon: `<line x1="6" y1="20" x2="6" y2="14"/><line x1="12" y1="20" x2="12" y2="4"/><line x1="18" y1="20" x2="18" y2="10"/><line x1="3" y1="20" x2="21" y2="20"/>`,
  },
  {
    label: "Player Builds",
    href: "/player-builds",
    group: "heroes",
    teaser: true,
    description: {
      en: "Artifact effects and Virtues top players run",
      de: "Artefakt-Effekte und Tugenden der Top-Spieler",
      es: "Efectos de artefactos y virtudes de los mejores jugadores",
      ru: "Эффекты артефактов и добродетели лучших игроков",
      zh: "顶尖玩家使用的神器效果与美德",
    },
    badge: { text: { en: "New", de: "Neu", es: "Nuevo", ru: "Новое", zh: "新" }, color: "var(--accent-new)", until: "2026-12-22" },
    icon: `<path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M23 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>`,
  },
  {
    label: "Tier List",
    href: "/tierlist",
    pinned: true,
    group: "heroes",
    teaser: true,
    description: {
      en: "Browse hero rankings in a visual gallery",
      de: "Heldenbewertungen in einer visuellen Galerie ansehen",
      es: "Explora las valoraciones de héroes en una galería visual",
      ru: "Просматривайте рейтинги героев в наглядной галерее",
      zh: "在可视化图鉴中浏览英雄评级",
    },
    icon: `<path d="M4 18h4"/><path d="M4 12h9"/><path d="M4 6h14"/><path d="m16 15 3 3 3-3"/><path d="M19 10v8"/>`,
  },
  {
    label: "Divine Throne Tier List",
    href: "/divine-throne-tierlist",
    group: "heroes",
    teaser: true,
    description: {
      en: "Which heroes gain the most from Divine Throne at level 10-20 and 30",
      de: "Welche Helden am meisten vom Divine Throne profitieren, Stufe 10-20 und 30",
      es: "Qué héroes ganan más con el Divine Throne en nivel 10-20 y 30",
      ru: "Какие герои получают больше всего от Divine Throne на уровнях 10-20 и 30",
      zh: "哪些英雄在神王宝座 10-20 级和 30 级收益最大",
    },
    badge: { text: { en: "New", de: "Neu", es: "Nuevo", ru: "Новое", zh: "新" }, color: "var(--accent-new)", until: "2026-12-21" },
    icon: `<path d="M8.5 5.5c1.2-1.5 5.8-1.5 7 0"/><path d="M8 9.5c0-1.4 1-2.5 2.3-2.5h3.4C15 7 16 8.1 16 9.5V16H8z"/><path d="M7 17v4M17 17v4M7 19h10"/><path d="M4 7h2M18 7h2"/>`,
  },
  {
    label: "Relic Investment",
    href: "/relic-investment",
    group: "heroes",
    teaser: true,
    description: {
      en: "See the recommended relic level for every rated hero",
      de: "Empfohlene Reliktstufe für alle bewerteten Helden",
      es: "Consulta el nivel de reliquia recomendado para cada héroe valorado",
      ru: "Рекомендуемый уровень реликвии для каждого оценённого героя",
      zh: "查看所有已评级英雄的推荐圣物等级",
    },
    badge: { text: { en: "New", de: "Neu", es: "Nuevo", ru: "Новое", zh: "新" }, color: "var(--accent-new)", until: "2026-08-17" },
    icon: `<path d="M12 2l3 5 5.5 1-4 4.2.8 5.8-5.3-2.5L6.7 18l.8-5.8-4-4.2L9 7z"/><circle cx="12" cy="11" r="2.5"/>`,
  },
  {
    label: "Tips",
    href: "/tips",
    group: "learn",
    teaser: true,
    description: {
      en: "Beginner tips and early game advice",
      de: "Anfängertipps und Ratschläge für den Spielstart",
      es: "Consejos para principiantes y para los primeros pasos",
      ru: "Советы для новичков и по началу игры",
      zh: "新手技巧与前期游戏建议",
    },
    badge: { text: { en: "Updated", de: "Aktualisiert", es: "Actualizado", ru: "Обновлено", zh: "已更新" }, color: "var(--accent-purple)", until: "2026-08-01" },
    icon: `<path d="M9.09 9a3 3 0 0 1 5.83 1c0 2-3 3-3 3"/><circle cx="12" cy="12" r="10"/><line x1="12" y1="17" x2="12.01" y2="17"/>`,
  },
  {
    label: "FAQ",
    href: "/faq",
    group: "learn",
    teaser: true,
    description: {
      en: "Answers to the mechanics questions players ask most",
      de: "Antworten auf die häufigsten Mechanik-Fragen der Spieler",
      es: "Respuestas a las preguntas de mecánicas más frecuentes",
      ru: "Ответы на самые частые вопросы об игровой механике",
      zh: "解答玩家最常问的机制问题",
    },
    badge: { text: { en: "New", de: "Neu", es: "Nuevo", ru: "Новое", zh: "新" }, color: "var(--accent-new)", until: "2027-01-14" },
    icon: `<path d="M21 11.5a8.4 8.4 0 0 1-9 8.4 8.5 8.5 0 0 1-3.8-.9L3 20l1.1-4.9A8.4 8.4 0 1 1 21 11.5z"/><path d="M9.7 9.2a2.4 2.4 0 0 1 4.6.8c0 1.6-2.3 2.2-2.3 2.2"/><line x1="12" y1="15.5" x2="12.01" y2="15.5"/>`,
  },
  {
    label: "Attributes",
    href: "/attributes",
    group: "learn",
    description: {
      en: "What each combat attribute does, with formulas and caps",
      de: "Was jedes Kampfattribut bewirkt, mit Formeln und Obergrenzen",
      es: "Qué hace cada atributo de combate, con fórmulas y límites",
      ru: "Что делает каждый боевой атрибут: формулы и лимиты",
      zh: "各战斗属性的作用、公式与上限",
    },
    icon: `<path d="M4 20V10M10 20V4M16 20v-7M22 20H2"/>`,
  },
  {
    label: "Hero Evolution",
    href: "/hero-evolution",
    group: "heroes",
    teaser: true,
    description: {
      en: "Every ascension step from a base copy to the highest evolution",
      de: "Alle Aufstiegsschritte von der Basiskopie bis zur höchsten Evolution",
      es: "Cada paso de ascensión desde una copia base hasta la evolución máxima",
      ru: "Все этапы возвышения от базовой копии до максимальной эволюции",
      zh: "从基础本体到最高进化的全部升阶步骤",
    },
    badge: { text: { en: "New", de: "Neu", es: "Nuevo", ru: "Новое", zh: "新" }, color: "var(--accent-new)", until: "2026-10-01" },
    icon: `<path d="M12 2l2.2 4.8L19 9l-4.8 2.2L12 16l-2.2-4.8L5 9l4.8-2.2z"/><path d="M5 15l1.2 2.8L9 19l-2.8 1.2L5 23l-1.2-2.8L1 19l2.8-1.2z"/><path d="M19 14l1 2 2 1-2 1-1 2-1-2-2-1 2-1z"/>`,
  },
  {
    label: "Totems",
    href: "/totems",
    group: "heroes",
    teaser: true,
    description: {
      en: "All totems with effects, tags & ratings",
      de: "Alle Totems mit Effekten, Tags und Bewertungen",
      es: "Todos los tótems con efectos, etiquetas y valoraciones",
      ru: "Все тотемы с эффектами, тегами и рейтингами",
      zh: "全部图腾的效果、标签与评分",
    },
    icon: `<path d="M12 2L8 6v3l-2 2v4l2 2v3l4 2 4-2v-3l2-2v-4l-2-2V6z"/><line x1="12" y1="2" x2="12" y2="22"/><line x1="8" y1="9" x2="16" y2="9"/><line x1="6" y1="15" x2="18" y2="15"/>`,
  },
  {
    label: "Summon Calculator",
    href: "/summon-calculator",
    group: "tools",
    teaser: true,
    description: {
      en: "Calculate target odds and expected copies from your saved summons",
      de: "Berechne Zielwahrscheinlichkeiten und erwartete Kopien aus deinen gespeicherten Beschwörungen",
      es: "Calcula las probabilidades objetivo y las copias esperadas a partir de tus invocaciones guardadas",
      ru: "Рассчитайте шансы на цель и ожидаемое число копий на основе ваших сохранённых призывов",
      zh: "根据已保存的召唤记录计算目标概率与期望获取数量",
    },
    icon: `<rect x="4" y="2" width="16" height="20" rx="2"/><line x1="8" y1="6" x2="16" y2="6"/><line x1="8" y1="11" x2="8" y2="11"/><line x1="12" y1="11" x2="12" y2="11"/><line x1="16" y1="11" x2="16" y2="11"/><line x1="8" y1="15" x2="8" y2="15"/><line x1="12" y1="15" x2="12" y2="15"/><path d="M15 14l2 2 3-4"/>`,
  },
  {
    label: "Artifact Recipe Calculator",
    href: "/artifact-recipe",
    group: "tools",
    teaser: true,
    description: {
      en: "Find the fewest spare artifacts that guarantee your refine targets",
      de: "Finde die wenigsten Ersatz-Artefakte, die deine Umschmiede-Ziele garantieren",
      es: "Encuentra el mínimo de artefactos de repuesto que garantiza tus efectos objetivo al refinar",
      ru: "Найдите минимум запасных артефактов, гарантирующий нужные эффекты при перековке",
      zh: "计算保证洗练目标词条所需的最少神器材料",
    },
    icon: `<path d="M10 2v7.527a2 2 0 0 1-.211.896L4.72 20.55a1 1 0 0 0 .9 1.45h12.76a1 1 0 0 0 .9-1.45l-5.069-10.127A2 2 0 0 1 14 9.527V2"/><path d="M8.5 2h7"/><path d="M7 16h10"/>`,
  },
  {
    label: "Virtue List",
    href: "/virtues",
    group: "heroes",
    teaser: true,
    description: {
      en: "Virtue sets, rarities and farming recommendations",
      de: "Tugenden-Sets, Seltenheiten und Farm-Empfehlungen",
      es: "Conjuntos de virtudes, rarezas y recomendaciones de farmeo",
      ru: "Наборы добродетелей, редкости и рекомендации по фарму",
      zh: "美德套装、稀有度与刷取建议",
    },
    icon: `<rect x="3" y="3" width="8" height="8" rx="1"/><rect x="13" y="3" width="8" height="8" rx="1"/><rect x="3" y="13" width="8" height="8" rx="1"/>`,
  },
  {
    label: "Artifact Enhancement Tool",
    href: "/artifact-enhancement",
    group: "tools",
    teaser: true,
    description: {
      en: "Preview awakened-effect values and enhancement success rates",
      de: "Vorschau auf Werte und Erfolgschancen bei Artefaktverbesserungen",
      es: "Previsualiza valores y probabilidades de mejora de artefactos",
      ru: "Просмотр значений и шансов усиления эффектов артефакта",
      zh: "预览神器强化效果数值与成功率",
    },
    icon: `<path d="M14.5 4.5 19 9l-9.8 9.8a2.8 2.8 0 0 1-4 0 2.8 2.8 0 0 1 0-4z"/><path d="m12 7 4 4"/><path d="M18 2v3M21 5h-3"/><path d="M4 10H2M3 9v2"/>`,
  },
  {
    label: "Wishlist",
    href: "/wishlist",
    group: "tools",
    teaser: true,
    description: {
      en: "Recommended F2P Wishlist picks for all four regular factions",
      de: "Empfohlene F2P-Wish-List-Picks für alle vier regulären Fraktionen",
      es: "Selecciones F2P recomendadas para las cuatro facciones normales",
      ru: "Рекомендуемые F2P-герои Wish List для четырёх обычных фракций",
      zh: "四个常规阵营的推荐零氪心愿单选择",
    },
    icon: `<path d="M12 21s-7-4.6-9.2-9.1C1 8.2 3.2 4 7.3 4c2 0 3.7 1.1 4.7 2.6C13 5.1 14.7 4 16.7 4c4.1 0 6.3 4.2 4.5 7.9C19 16.4 12 21 12 21z"/><path d="m16.5 7 .5 1.5 1.5.5-1.5.5-.5 1.5-.5-1.5-1.5-.5 1.5-.5z"/>`,
  },
  {
    label: "Banners",
    href: "/banners",
    group: "whatson",
    teaser: true,
    description: {
      en: "Every summon banner: running, upcoming and past.",
      de: "Alle Beschwörungs-Banner: laufend, kommend und vergangen.",
      es: "Todos los banners de invocación: actuales, próximos y pasados.",
      ru: "Все баннеры призыва: текущие, будущие и прошедшие.",
      zh: "所有召唤卡池：进行中、即将开启与已结束。",
    },
    icon: `<rect x="3" y="4" width="18" height="18" rx="2" ry="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/><path d="M12 12.5l1.1 2.2 2.4.4-1.7 1.7.4 2.4-2.2-1.1-2.2 1.1.4-2.4-1.7-1.7 2.4-.4z"/>`,
  },
  {
    label: "Events",
    href: "/events",
    group: "whatson",
    teaser: true,
    description: {
      en: "Global event calendar: what is running and what comes next",
      de: "Globaler Event-Kalender: was läuft und was als Nächstes kommt",
      es: "Calendario global de eventos: qué está activo y qué viene después",
      ru: "Календарь событий Global: что идёт сейчас и что дальше",
      zh: "全球服活动日历：当前进行与即将开始的活动",
    },
    icon: `<rect x="3" y="4" width="18" height="18" rx="2" ry="2"/><line x1="16" y1="2" x2="16" y2="6"/><line x1="8" y1="2" x2="8" y2="6"/><line x1="3" y1="10" x2="21" y2="10"/>`,
  },
  {
    label: "Formations",
    href: "/formations",
    group: "whatson",
    teaser: true,
    description: {
      en: "Totem and 5 heroes for Odyssey, Tower, Faction Tower and PVP",
      de: "Totem und 5 Helden für Odyssey, Tower, Fraktions-Tower und PVP",
      es: "Tótem y 5 héroes para Odyssey, Torre, Torre de facción y PVP",
      ru: "Тотем и 5 героев для Odyssey, Башни, Башни фракций и PVP",
      zh: "奥德赛、塔、阵营塔与PVP的图腾加5英雄阵容",
    },
    badge: { text: { en: "New", de: "Neu", es: "Nuevo", ru: "Новое", zh: "新" }, color: "var(--accent-new)", until: "2027-01-14" },
    icon: `<circle cx="12" cy="5" r="2"/><circle cx="5" cy="14" r="2"/><circle cx="12" cy="14" r="2"/><circle cx="19" cy="14" r="2"/><circle cx="8.5" cy="20" r="1.5"/><circle cx="15.5" cy="20" r="1.5"/>`,
  },
  {
    label: "Gift Codes",
    href: "/gift-codes",
    group: "whatson",
    teaser: true,
    description: {
      en: "Active in-game gift codes with one-click copy",
      de: "Aktive Geschenk-Codes mit Ein-Klick-Kopieren",
      es: "Códigos de regalo activos con copia en un clic",
      ru: "Актуальные подарочные коды с копированием в один клик",
      zh: "当前可用礼包码，一键复制",
    },
    icon: `<rect x="3" y="8" width="18" height="4" rx="1"/><path d="M12 8v13"/><path d="M19 12v7a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2v-7"/><path d="M7.5 8a2.5 2.5 0 0 1 0-5C11 3 12 8 12 8s1-5 4.5-5a2.5 2.5 0 0 1 0 5"/>`,
  },
  {
    label: "Virtue Wizard",
    href: "/virtue-wizard",
    group: "tools",
    teaser: true,
    description: {
      en: "Fit Virtue sets onto your hero's grid",
      de: "Virtue-Sets auf das Helden-Grid legen",
      es: "Encaja conjuntos de Virtud en la cuadrícula del héroe",
      ru: "Разместите наборы Добродетелей на сетке героя",
      zh: "将美德套装放入英雄网格",
    },
    badge: { text: { en: "New", de: "Neu", es: "Nuevo", ru: "Новое", zh: "新" }, color: "var(--accent-new)", until: "2026-09-01" },
    icon: `<rect x="3" y="3" width="18" height="18" rx="2"/><path d="M3 9h18M3 15h18M9 3v18M15 3v18"/><rect x="3" y="3" width="6" height="6" rx="1" fill="currentColor" stroke="none" opacity="0.35"/>`,
  },
  {
    label: "About",
    href: "/about",
    group: "meta",
    icon: `<circle cx="12" cy="12" r="10"/><path d="M12 16v-4"/><path d="M12 8h.01"/>`,
  },
];

/** Badge for an entry, or undefined once its `until` date has passed (evaluated at build time). */
export function activeBadge(entry: NavEntry): NavEntry["badge"] {
  const badge = entry.badge;
  if (!badge) return undefined;
  if (badge.until && new Date(badge.until + "T23:59:59") < new Date()) return undefined;
  return badge;
}

/** Entries shown on the index.astro teaser grid, in array order. */
export const teaserEntries = navEntries.filter((e) => e.teaser);
