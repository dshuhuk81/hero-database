# KR events board (/kr/events) - design

Date: 2026-12-11. Status: approved in conversation (approach A, page fully in Korean).

## Intent

A Korean-language overview of all scheduled events of the Korean client
(`com.hkgt.mot.kr.gp`, "Immortal Rising"), for Korean players. Same board as
`/events` (timeline, list, "right now", category filter, event dialog), fed by the
KR client config through the same pipeline as Global.

The page is reachable by URL only: not in the site navigation, not in the sitemap,
`noindex`. The site itself stays Global-first; this is a deliberate, isolated
exception (see memory note "global-data-only").

## Goals

- `/kr/events` shows every KR event with an absolute 2026-2027 date, in Korean.
- Data comes from the KR client via `emu_status.py --pull` -> `unpack_config.py` ->
  `export_events.py` -> `npm run import:game-data`, like Global.
- Board changes made later on `/events` apply to `/kr/events` automatically.

## Non-goals

- No rank/wishlist/daily rewards and no gift codes on the KR page (that data is Global).
- No `ko` site locale, no Korean navigation, no other Korean pages.
- No links to hero pages from KR events (unchanged from Global: the board has none).

## Anti-goals (failure even if it works)

- `/events` (all locales) looks or behaves differently after the refactor.
- Placeholder dates (2099, 2001, ...) or relative newbie offsets appear on the KR page
  (memory "no-placeholder-dates").
- `/kr/events` shows up in the sitemap, the nav, hreflang alternates or search results.

## Approaches considered

- **A) Shared board component (chosen).** Extract the board from
  `src/components/pages/EventsPage.astro` into a component that takes events, copy and
  options as props. `/events` and `/kr/events` become thin wrappers. Later board work
  lands on both. Cost: touches the live events page, needs a careful regression check.
- B) Standalone copy (`KrEventsPage.astro`). Fast and risk-free for `/events`, but about
  500 duplicated lines that drift. Rejected by the user.

## Data pipeline

KR pull already verified on 2026-12-11: data folder
`/sdcard/Android/data/com.hkgt.mot.kr.gp/files` (no root), packages `config.zip`,
`deflate_config_default.zip`, `deflate_config_ko_kr.zip`; `unpack_config.py` decrypts
them into `out/emu_pull/<date>_plain/kr/x_kr` (config under `client/config/`, language
chunks under `KO_KR/`, readable like `language_pairs()` in `export_hero_releases_md.py`).

1. `tools/android/scripts/emu_status.py`: add `"kr": "com.hkgt.mot.kr.gp"` to `PACKAGES`.
2. `tools/android/scripts/export_events.py`: add a region switch.
   - `--region global` (default) keeps today's behaviour byte-for-byte.
   - `--region kr --client <x_kr dir>`: reads the same `client/config/active/*` files,
     same filters (no time, relative offsets, years outside 2026-2027, end-year fix),
     same `SERIES` table for family/series/category.
   - KR label: `active.json` `title` key resolved in `KO_KR` (49 of 110 events today).
     Events without a title (60: Treasure Hunt, Team Boss, Choice Gift, ...) get a
     Korean template per series (written by the builder, e.g. Treasure Hunt phase n),
     and `derivedLabel: true`. Hero banner / shop / Sea War labels use the KR hero name.
   - KR hero name: `hero_detail.json` `name` (`tid#HeroName_<id>`) resolved in `KO_KR`;
     the export writes it as `hero` (Korean). `heroGameId` stays for thumbnails.
   - `family` for KR: Korean family name (builder's translation of the family list).
   - Output `out/site_data/events.kr.json` (`"client": "KR"`) and
     `events.kr.report.json`; does not need `hero_releases.json`.
3. `scripts/import-game-data.mjs`: `events.kr.json` is optional (like odyssey/bosses);
   when present, validate with the existing `validateEvents`, keep `firstSeen` against
   the committed `src/data/generated/events.kr.json` (same logic as Global), write it.
4. `src/data/eventsKr.ts`: same shape as `eventsGlobal.ts` (`GlobalEvent` type reused),
   `hero` taken from the JSON, meta `source` in Korean.

## Page

- New `src/components/events/EventBoard.astro` (name is the builder's call): everything
  from `events-overview` to the client `<script>` that is board, not page chrome.
  Props: events, meta (client, generated date), strings (copy + scriptCopy + category
  labels, already in the target language), `dateLocale` (`en`... / `ko-KR`),
  `rewards` (optional; absent -> no reward section), `timeZoneLabel` (Global keeps "UTC").
- `EventsPage.astro` keeps `Base`, `PageHero`, `GiftCodes`, reward flattening and the
  5-language copy, and renders `EventBoard`. Output must stay identical.
- `src/pages/kr/events.astro`: `Base` with `noindex`, html `lang="ko"`, no hreflang
  alternates; Korean `PageHero` and board strings; no GiftCodes, no rewards.
- `Base.astro`: smallest possible addition for `lang` override and suppressing the
  alternate links (e.g. `lang?: string`, `alternates?: boolean`). Nav and footer stay
  as they are (English) - builder's call, since the site has no Korean chrome.
- `astro.config.mjs`: sitemap `filter` excluding `/kr/`.
- The "UTC" corner label: the KR config dates carry no time zone either; the KR page
  shows a neutral Korean label ("날짜") instead of claiming a zone.
- Styles: reuse `src/styles/events.css`; no inline CSS, no new tokens expected.

## Korean copy

UI strings (headline, filters, "today", "ends in {n}d", category names, empty states)
are written by the builder in Korean. Game names come only from the client. The user
should have a native speaker glance at the UI strings; they are listed in one place in
the KR page file so they are easy to review.

## Verification

- `npm run check` passes.
- `/events` and `/de/events` render as before (visual compare before/after in the dev
  server: overview, right-now, timeline, list, dialog with rewards).
- `/kr/events`: Korean labels, hero thumbnails, no rewards, `noindex` meta, `lang="ko"`,
  not in the built sitemap (user runs the build).
- `python3 -I export_events.py --region global ...` output is unchanged against the
  committed `events.global.json` (apart from `generatedAt`).

## Left to the builder

File and component names, Korean template wording, how copy is passed (one object vs.
several props), whether `eventTimeline.js` needs any change (expected: none).
