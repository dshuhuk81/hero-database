# KR Events Board Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A Korean, URL-only `/kr/events` board fed by the KR client config, sharing the board component with `/events`.

**Architecture:** `export_events.py` gains `--region kr` (Korean labels from `KO_KR`), the importer copies an optional `events.kr.json`, and the board part of `EventsPage.astro` moves into `EventBoard.astro`, which both pages render.

**Tech Stack:** Python 3 (tools/android), Node (node:test), Astro 5 + TS.

**Spec:** `docs/superpowers/specs/2026-12-11-kr-events-board-design.md`

## Global Constraints

- `/events` (all locales) output must not change; `--region global` export must not change.
- Only absolute 2026-2027 dates (existing filters), no placeholder dates.
- `/kr/events`: `noindex`, `lang="ko"`, no hreflang alternates, not in sitemap, not in nav.
- No inline CSS (use `src/styles/events.css`), no emojis / non-ASCII in code comments (Korean copy strings are data, allowed).
- Never run `npm run build`; the user builds.

## Review Focus

- KR event whose `title` key is missing from `KO_KR` -> Korean series template, `derivedLabel: true` (test in Task 1).
- KR hero id with no `HeroName_<id>` text -> label falls back to `영웅 <id>`, no crash (test in Task 1).
- First KR import with no committed `events.kr.json` -> no `firstSeen` flags (test in Task 2).
- Importer run without `events.kr.json` in `out/site_data` -> behaves exactly as today (test in Task 2).
- `/events` in `de` after refactor -> identical HTML to before (diff in Task 3).

---

### Task 1: KR export

**Files:**
- Modify: `tools/android/scripts/export_events.py`, `tools/android/scripts/emu_status.py` (`PACKAGES` += `"kr": "com.hkgt.mot.kr.gp"`)
- Test: `tests/test_android_tools.py` (new class `ExportEventsKrTests`)

**Interfaces:**
- Produces: `out/site_data/events.kr.json` = `{"generatedAt", "client": "KR", "events": [GlobalEvent-shaped + "hero"?: str]}`; functions `language_pairs(dir: Path) -> dict[str,str]` and `build_events(cfg: Path, label_for, hero_name) -> (events, report)` usable from tests.
- CLI: `export_events.py --region kr --client <x_kr> [--out out/site_data]`; `--global` stays required only for `--region global`.

- [ ] Step 1: tests with a tiny fake config dir (active.json, new_card_push, active_heroshop, active_gacha_optional, hero_detail.json, KO_KR/1 as raw-deflate JSON list):
  - title key `LUCKYPIN_ACTIVE_TITLE` -> label `"행운의 룰렛"`, no `derivedLabel`.
  - empty title, open_id 20056 version 3 -> label `"보물 찾기 · 3단계"`, `derivedLabel: True`.
  - banner 20039 with new_hero_id 101, `tid#HeroName_101` = `"물병자리"` -> `hero == "물병자리"`, `heroGameId == 101`.
  - hero id 999 without name -> label contains `"영웅 999"`.
  - start `2099-07-01 00:00:00` -> excluded.
- [ ] Step 2: run `~/Downloads/Sites/android/.venv-arm/bin/python -m unittest tests.test_android_tools -k Kr` -> FAIL.
- [ ] Step 3: refactor the loop into `build_events`; add `KR_SERIES` (open_id prefix -> Korean family, Korean template) next to `SERIES`; KR label = `KO_KR[title]` else template; family for KR = Korean family. Global path keeps `event_labels.json` + hero_releases names.
- [ ] Step 4: tests PASS; then regression: run global export into a temp dir and compare `events` with committed `src/data/generated/events.global.json` ignoring `firstSeen` -> identical.
- [ ] Step 5: run real KR export on `out/emu_pull/20261211_plain/kr/x_kr`; check report counts. Commit.

### Task 2: Import events.kr.json

**Files:**
- Modify: `scripts/lib/game-data.mjs` (add `applyFirstSeen(events, previousEvents | null) -> added[]`), `scripts/import-game-data.mjs`
- Test: `tests/game-data.test.mjs`

- [ ] Step 1: tests: known event keeps `firstSeen`; new event gets `generatedAt` date; `previous === null` -> nothing flagged, returns `[]`.
- [ ] Step 2: `node --test tests/game-data.test.mjs` -> FAIL.
- [ ] Step 3: implement; importer uses it for Global (same output) and for optional `events.kr.json` (validate with `validateEvents`, write to `src/data/generated/events.kr.json`).
- [ ] Step 4: tests PASS; `npm run import:game-data` -> Global files unchanged (`git diff --stat` shows only events.kr.json). Commit.

### Task 3: EventBoard component

**Files:**
- Create: `src/components/events/EventBoard.astro`, `src/data/eventsKr.ts`
- Modify: `src/components/pages/EventsPage.astro`

**Interfaces:**
- `EventBoard` props: `events: (GlobalEvent & { heroImage?: string|null })[]`, `meta: { client: string; generatedLabel: string }`, `copy: { source, updated, title, description, today, previous, next, all, empty, selectEvent }` (strings), `scriptCopy: Record<string,string>`, `categories: {id,label}[]`, `dateLocale: string`, `zoomSuffix: string`, `timeZoneLabel: string`, `rewards?: Record<string, unknown>`.
- `eventsKr.ts` exports `krEvents: GlobalEvent[]`, `krEventsMeta`.

- [ ] Step 1: save `curl -s localhost:4321/events` and `/de/events` HTML from the dev server before the change.
- [ ] Step 2: move markup + script into `EventBoard`; `EventsPage` keeps Base, PageHero, GiftCodes, reward flattening, hero image mapping, 5-language copy. Move `heroImage()` to `src/utils/heroThumb.ts` (`heroThumbUrl(gameId?: number): string | null`) for reuse.
- [ ] Step 3: `npm run check` passes; re-fetch both pages and diff (ignore Astro hash/asset names) -> no content difference. Commit.

### Task 4: /kr/events page

**Files:**
- Create: `src/pages/kr/events.astro`
- Modify: `src/layouts/Base.astro` (`lang?: string` overrides html `lang`/`data-lang`), `astro.config.mjs` (`sitemap({ filter: (page) => !page.includes("/kr/") })`)

- [ ] Step 1: page renders `Base` (`noindex`, `lang="ko"`, Korean title/description), `PageHero` with Korean text, `EventBoard` with `krEvents`, Korean copy, `dateLocale="ko-KR"`, `zoomSuffix="일"`, `timeZoneLabel="날짜"`, no rewards.
- [ ] Step 2: `npm run check`; dev server `/kr/events`: Korean labels, thumbnails, `<meta name="robots" content="noindex, nofollow">`, `lang="ko"`, no `hreflang` links, no language switcher. `/events` diff still clean. Commit.
