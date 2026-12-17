# AGENTS.md

Guidance for AI coding agents working in this repository. Read this before making changes.

## Project overview

This is a fan-made database and guide site for the mobile gacha game **Motto Immortal**, published at `https://motto-immortal-db.com`. It is a content-heavy static site: heroes, stats, skills, relics, synergy tags, tier ratings, team compositions, bosses, virtues, totems, events, written guides. The tower-defense game moved to its own repo and site (the-last-crossing, https://tower.motto-immortal-db.com) on 2026-10-12; old `/games/tower-defense` URLs redirect there via `public/_redirects`.

The project is built with **Astro 7** (`output: 'static'`) and plain TypeScript/JavaScript — there is no React, Vue, or other frontend framework. Styling is plain CSS and global CSS token files. The site is deployed to **Cloudflare Pages** from the `dist/` output; build and deploy are handled by Cloudflare (no CI deploy workflow in this repo). Static assets (hero images, skill icons) are served from **Cloudflare R2** (`pub-e35e94828bf347ca93c3d2c6a50d06f6.r2.dev`), with some files under `public/`. In dev, requests to `/r2/*` are proxied to R2 by the Vite config so the browser revalidates assets (`astro.config.mjs`).

Game knowledge matters as much as code knowledge here. Do not invent game facts. Prefer existing JSON data, markdown guides in `docs/`, `data-mine/`, or clearly marked community data.

Several root-level markdown files are design docs and working memory, not code: `PROJECT_MEMORY.md` (agent working memory, notes documentation drift), `WORKFLOWS.md` (German, operational workflows — helpful background but cross-check against `package.json` and the actual scripts before acting).

## Technology stack

- Astro 7, static output, sitemap integration, strict TypeScript (`tsconfig.json` extends `astro/tsconfigs/strict`).
- Node >= 22.12 (see `package.json` engines and `.nvmrc`). The repo is ESM (`"type": "module"`); most scripts are `.mjs`/`.js`, a few are `.cjs` or Python (3.14).
- Runtime dependencies are intentionally small: `astro`, `express`, `cookie`, `dotenv`. Express powers the local utility server `api-server.js` — it is not part of the deployed site.
- Two **Cloudflare Pages Functions** run server-side: `functions/api/question.js` (POST endpoint for the Ask dialog, forwards a question to a Discord webhook via the `DISCORD_QUESTION_WEBHOOK` secret) and `functions/heroes/cards/[file].js` (same-origin proxy for hero card images from R2). The old `hero-submission.js` left with the tower defense game.
- `api-server.js` uses Supabase (`@supabase/supabase-js`), but that package is not declared in `package.json` — it resolves from `node_modules`. Treat this as technical debt; do not extend it without flagging it.
- i18n: locales `en`, `de`, `es`, `ru`, `zh` (`src/i18n/config.ts`). Only a subset of routes is localized under `src/pages/[locale]/` (note the existing typo: the wishlist page and its route are spelled `wishlisht` — keep URLs stable, do not "fix" the public path).

## Repository layout

- `src/pages/` — Astro routes. Top level holds the main site pages (`heroes`, `tierlist`, `bosses`, `virtues`, `artifacts`, `events`, `summon-calculator`, `status`...). `src/pages/[locale]/` holds localized variants. `src/pages/heroes/[id].astro` generates one static page per hero from the JSON data.
- `src/components/` — Astro components, grouped by area: page-level components in `pages/`, reusable UI primitives in `ui/`, plus shared layout pieces (`Sidebar.astro`, `Footer.astro`, `filter.astro`).
- `src/layouts/` — `Base.astro` and `GameLayout.astro`.
- `src/data/` — the content core. `heroes/*.json` (one file per hero, ~90 heroes — this is the source of truth for hero data), `all_heroes_db.json` (generated merge of all hero files), `tags.json` + `tagRules.json`, `virtues.json` + `virtueRules.json`, `ratings/` (rating system code + data), `bosses.json`, `guides.ts`, `nav.ts`, `eventsGlobal.ts`, `game_id_mapping.json` (maps project hero ids to internal game data ids).
- `src/game/media/`, `src/game/moodboards/` hold art direction assets.
- `src/i18n/`, `src/utils/` (`heroTags.js`, `synergyTags.js`, `ratingScale.ts`), `src/styles/`.
- `public/` — static assets served as-is (`heroes/`, `skills/`, banners, ...).
- `scripts/` — ~80 Node/Python tools: data merge and validation, imports, R2 upload/download, and image variant generation.
- `tests/` — `rating-system.test.mjs` (node:test) and `test_combat_analysis.py` (unittest; imports `combat_analysis.py` from the repo root).
- `functions/` — the Cloudflare Pages Functions (`api/question.js`, `heroes/cards/[file].js`).
- `extracted/`, `artifacts/`, `assets/`, `data-mine/`, `outputs/`, `design-system/` — extracted game assets, generated art, research notes, and design-system docs. Mostly inputs/outputs of asset pipelines, not application code.

## Build and run commands

- `npm run dev` — Astro dev server.
- `npm run dev:all` — dev server plus the local Express API server (`api-server.js`, port 3001, requires `.env.local` with Supabase keys).
- `npm run build` — production build into `dist/`.
- `npm run preview` — preview the built site.
- `npm run check` — `astro check` (TypeScript).

**Do not run `npm run build` on your own initiative.** The user runs builds themselves and will ask you to inspect failures.

## Data workflows (run these after editing data)

The rule: after changing hero source data, regenerate the derived files and validate, or the pre-commit hook will block the commit.

- Edit `src/data/heroes/*.json` → `npm run after:hero-edit` (merges `all_heroes_db.json`, validates tags).
- Edit `src/data/tags.json` → `npm run after:tags`.
- Import boss data (`npm run import-attack-rates`) → `npm run after:boss-import`.
- Broader checks: `npm run validate:all`.
- FAQ, attributes, glossary: edit `src/data/faq.json` (answers, tagged by hero, attribute and system), `src/data/attributes.json` (one `/attributes/<slug>` page each) or `src/data/glossary.json` by hand, no regeneration step. `src/data/faq.ts` resolves tags for the FAQ page, hero pages and attribute pages. Public text states facts plainly: no notes about the game client, no source or "untested" disclaimers (provenance stays in the `sources` field of the JSON, which is not rendered).
- Skill Debuff/Control chips on hero pages: `src/data/generated/skill-facts.json`, generated by `tools/android/scripts/export_skill_facts.py` (usage in its docstring; needs the unpacked client config and Lua dump in the Android data directory). Corrections that were checked against the skill text live in `src/data/skillFactsOverrides.json`; rerun the script after a new client pull and review the printed review file. Chips only ever show positives.
- Gift codes: edit `src/data/giftCodes.json` by hand (no regeneration step). Template and field rules are in the header comment of `src/data/giftCodes.ts`. Codes disappear from the site on their own after `expires`.
- Supporters: `src/data/supporters.json`, only with the donor's consent (display name of their choice). See the header comment of `src/data/supporters.ts`.

The pre-commit hook (`.githooks/pre-commit`) rejects commits where hero JSON or `tags.json` changed but `src/data/all_heroes_db.json` was not regenerated and staged. Fix by running the workflow above, `git add` the generated file, and commit again. Emergency escape: `git commit --no-verify`.

## Testing

Tests are plain `node --test` runner scripts and Python `unittest` — no Jest/Vitest/pytest.

- `npm run test:ratings` — rating system unit tests (`tests/rating-system.test.mjs`).
- `npm run validate:all` — data quality validation (tags, virtue rules, comp rules, bosses).
- `npm run validate:ratings` / `ratings:report` — rating data checks.
- Python: `python -m unittest tests.test_combat_analysis` (needs repo root on `PYTHONPATH` for `combat_analysis.py`).

Run the tests that cover what you changed; do not re-run the full suite after unrelated edits. Do not write tests for reversible, low-impact changes that merely mirror the implementation.

## Code and contribution conventions

- Generated data files (`src/data/all_heroes_db.json`) must stay in sync with their sources — see the pre-commit hook above.
- Several docs mention files that no longer exist (`generator.js`, `validate-pvp-ratings.js`, `src/data/derived/`). Treat `WORKFLOWS.md` and `PROJECT_MEMORY.md` as background; verify script names against `package.json` before running them.
- Keep public URLs stable (including the `wishlisht` typo).
- Ask for confirmation before adding new production dependencies.

## Security and secrets

- Never commit secrets. Cloudflare secrets (e.g. `DISCORD_HERO_WEBHOOK`) live in the Cloudflare dashboard; local equivalents go in `.env.local` / `.dev.vars`, which are gitignored.
- `.env.r2` holds R2 credentials for the upload/download scripts.
- The GitHub workflow `.github/workflows/supabase-keepalive.yml` pings Supabase on a schedule and uses repository secrets only.
