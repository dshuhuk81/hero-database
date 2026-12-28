# Game-data tools (Android client)

Scripts that pull data and art out of the Motto Immortal Android clients (Global and CN) and turn it
into the files this site imports. The code lives here, in git. The heavy data stays outside the repo:
APKs, client dumps, extracted art, `out/` (several GB) in the **data directory**.

```
ANDROID_DATA_DIR   data directory, default ~/Downloads/Sites/android
ANDROID_PYTHON     interpreter with UnityPy etc., default $ANDROID_DATA_DIR/.venv-arm/bin/python
```
Python dependencies: `requirements.txt` (a Python 3.9 venv is what ran so far).

## Run a script
```bash
tools/android/run.sh <script> [args]     # runs from $ANDROID_DATA_DIR so relative out/ paths work
```

## Separate CN and Global hero-release Markdown exports

From the Android data directory (`~/Downloads/Sites/android`), export an existing pull:

```bash
.venv-arm/bin/python -I scripts/export_hero_releases_cn.py out/emu_pull/20261111/cn
.venv-arm/bin/python -I scripts/export_hero_releases_global.py out/emu_pull/20261111/global
```

Each command decrypts and unpacks only its own client, then writes
`out/site_data/HERO_RELEASES_CN.md` or `out/site_data/HERO_RELEASES_GLOBAL.md`.
Both flattened pulls (`cn/data/packages`) and fresh ADB pulls (`cn/files/data/packages`) are accepted.
For a fresh snapshot, start the emulator yourself, open each client and let its resources finish downloading,
then run `.venv-arm/bin/python -I scripts/emu_status.py --pull --out out/emu_pull/20261112`
and pass the corresponding `20261112/cn` or `20261112/global` directory to the commands above.
No Frida hook or RAM scan is needed for these exports; the stored client configuration and language packages suffice.

Already unpacked configs work too (Python standard library only):

```bash
python3 -I scripts/export_hero_releases_cn.py out/emu_pull/20261111_plain/x_cn
python3 -I scripts/export_hero_releases_global.py out/emu_pull/20261111_plain/x_global
```

Options: `--out <file.md>`, `--today YYYY-MM-DD` (classification date, not the snapshot date),
`--language-dir <folder-or-json>` (override the matching language source).
From the website repository, `tools/android/run.sh <script.py> ...` works as usual.

The reports keep **every `hero_detail` record**, including heroes without dates, invisible entries and
placeholder dates. IDs 1000–5999 appear in the main table; other entries (NPCs/tests/variants) appear separately.
`enable_time` is preserved with its time component. Missing dates do not imply a launch release;
`2099-*` and `2027-12-12*` are marked using the existing project placeholder rule.
The report contains release-related fields, not a full hero stats/skills dump.

CN names are referenced by keys such as `tid#HeroName_4016` and resolved through the client's raw-Deflate
`ZH_CN` language chunks (e.g. `贞德`). Global uses its own `EN_US` chunks. The original key, resolved name,
presence of Han characters and internal portrait name (e.g. `ZhenDe`) are separate columns.
Missing translations stay visibly unresolved; no English mapping or other client's names are substituted.
The CN monolithic `deflate_config.zip` is unpacked alongside `config.zip`; Global has split
`deflate_config_*.zip` files. Exports do not update website JSON or import anything.

Offline regression tests (run from the data directory with the existing dependency venv):

```bash
.venv-arm/bin/python -m unittest discover -s scripts -p 'test_hero_release_md.py'
```

## Friends' mercenary heroes (artifacts, effects, virtues) from RAM
`export_mercenaries.py` reads the borrowable heroes of all friends out of the running Global client.
Needs the rootable AVD (Google APIs image, logged in), the client on the Mercenary screen (Deity List).
The data is only in memory while a hero's popup was opened, so each hero is tapped once; the script is read-only
and never presses "Request". Output goes to `out/mercenaries/` (outside the repo).
```bash
tools/android/run.sh export_mercenaries.py scan --hero-list   # full hero list (ids, evo, owners), slow host read
tools/android/run.sh export_mercenaries.py tap 148,1465 343,1465 ...   # tap cells, scan after each, close popup
tools/android/run.sh export_mercenaries.py coverage           # which hero ids are still missing
tools/android/run.sh export_mercenaries.py build              # names from the client config -> mercenaries_all.json/.md
```
Cell grid, scrolling and caveats (virtues = `collection_grid`, assumed) are in the script's docstring.

## Refresh events and release dates (one command)
With the Global client in the running emulator (open it once and visit the lobby). CN is optional: if it is not
installed, the CN release dates and version of the last run are kept.
```bash
tools/android/refresh-events.sh
```
It pulls into `out/emu_pull/<today>`, unpacks the config, exports, and runs `npm run import:game-data`. Events that are new
in the committed file get `firstSeen`; the events page shows a "New" pill on them for 7 days. Then `npm run build` and commit `src/data/generated/`.
Hero art still needs the manual steps below.

## Refresh the site data (full flow, step by step)
Needs the emulator with the Global client: `tools/android/run.sh restart_emulator.sh --launch global`, then open the game
once and visit the lobby so it downloads its current resources.

```bash
D=out/emu_pull/<date>                                   # a new folder per pull
tools/android/run.sh emu_status.py --pull               # 1. copy the game data from the emulator (read-only, no root)
tools/android/run.sh unpack_config.py $D/global         # 2. decrypt + unpack the config -> ${D}_plain/x_global   (repeat with $D/cn for CN)
X=${D}_plain

# a) release dates and b) events   (data contract: docs/superpowers/specs/2026-10-28-phase1-data-contract-design.md)
tools/android/run.sh export_hero_releases.py --global $X/x_global --cn $X/x_cn --client-global vNNNNNN --client-cn 1.0.13
tools/android/run.sh export_events.py        --global $X/x_global --heroes out/site_data/hero_releases.json
tools/android/run.sh export_release_schedule_md.py       # optional overview in out/site_data/RELEASE_SCHEDULE.md
tools/android/run.sh export_bosses.py --global $X/x_global --icons <repo>/public/items/bosses   # boss rewards + 96px icons (needs Pillow)
npm run import:game-data                                 # validates and copies into src/data/generated/ (commit those)

# c) hero art
tools/android/run.sh extract_hero_art.py $D/global/data/packages --out out/art_new_global
tools/android/run.sh build_site_assets.py --config $X/x_global --art out/art_new_global out/art_global --write   # -> out/site_public (first folder wins)
```
`vNNNNNN` is the Global resource version (the number of the folder in `$D/global/download/`, e.g. 102687).
The exports write only to `$ANDROID_DATA_DIR/out/site_data/`; `npm run import:game-data` reads them from there.
Without `--write`, `build_site_assets.py` is a dry run that prints what it would build and what it skips.

### After the import (a, b)
- Read the import warnings: an unknown game id means the hero is missing in `src/data/game_id_mapping.json`.
- New heroes need `src/data/heroes/<id>.json` and an entry in `src/data/summonSchedule.ts` (order, pull quality; `estimatedDate` only for a guess).
- `npm run build`, tests, commit `src/data/generated/`, deploy.

### After the art build (c)
- `build_site_assets.py` skips and reports portraits without transparency (`portrait_opaque`) and portraits shared by several heroes (`portrait_shared`). Look at both lists; do not use `--allow-opaque` casually.
- Copy `out/site_public/heroes/*.webp` to `public/heroes/`, run `npm run build:hero-variants` for `cards/` and `thumbs/`, look at every new image on a dark background.
- `npm run upload-assets:changed` (or `-- --exact key1,key2 --force` to replace existing files), then `node scripts/check-r2-refs.mjs`.
- Replacing an existing image: bump `HERO_IMAGE_VERSION` (`?v=` in the pages), the files are cached for a year.

## Scripts
| Script | Purpose |
|---|---|
| `export_hero_releases.py` | `hero_releases.json`: game id, Global/CN release dates, portrait name |
| `export_hero_releases_cn.py`, `export_hero_releases_global.py` | independent complete client release reports in Markdown, including localized names and undated entries |
| `export_events.py` | `events.global.json` (+ report): every dated Global event, banners with `heroGameId` (also reruns) |
| `export_release_schedule_md.py` | human-readable release overview |
| `unpack_config.py` | decrypts and unpacks the config zips of a pull into `x_<label>/` |
| `extract_hero_art.py`, `update_global_art.py` | hero portraits (cutouts only) and skill icons from client bundles / patches |
| `extract_all_art.py` | every UI texture/sprite of a client (APK or `data/packages`) -> `out/art_all/<source>/<group>/<bundle>/*.png` + `index.tsv` |
| `build_site_assets.py` | WebP portraits and skill icons for the site; skips portraits without alpha or shared by several heroes |
| `emu_status.py`, `restart_emulator.sh`, `ram_scan.py`, `motto_crypt.py` | emulator control, memory scan, config decryption |
| `skill_contact_sheet.py` | contact sheet for skill icon checks |

## Known pitfall: white hero backgrounds
The older bundles (APK, CDN patch via `update_global_art.py`, folders `out/art_global` / `out/art_cn`) hold opaque 1024x2048
portraits with a white background for many older heroes. The emulator's `data/packages` (`new_texture_ui_herofigure_*`) give
transparent 838x2048 cutouts (`out/art_new_global`, `out/art_new_cn`; the repo also has them in `extracted/UI_Hero_Portraits`).
The scripts now guard against this: `extract_hero_art.py` skips portraits without transparency (`--keep-opaque` overrides),
`build_site_assets.py` reports and skips them (`portrait_opaque`) and takes several art folders, the first one wins.
The game's `hero_skin` also points several heroes at one portrait (Canopic Jar, Jinchan, Kraken, Nymphia, Ratatoskr, Tailao,
Treant, Ushabti and Cancer all at `Juxiezuo`); those are reported as `portrait_shared` and their images need another source.

## Editing
Edit the scripts in this repository only. If the data directory has a `scripts` entry, it is a symlink to `tools/android/scripts`.

## Upcoming-hero previews (`/heroes/upcoming/<id>`)
For every `src/data/heroes/*.json` with `"release": false`, export the CN attributes and Chinese skill texts:
```bash
tools/android/run.sh export_upcoming_heroes.py --cn out/emu_pull/<date>_plain/x_cn
```
It writes `src/data/upcoming-heroes/<id>.json` (stats at level 300, raw Chinese text, skill-icon names and the
hero-screen backdrop from `hero_skin.json`). The `en` fields are filled in by hand (official Global text where it
exists, otherwise a translation of the Chinese) and survive re-runs while the Chinese text is unchanged.
Assets the page needs on R2: `skills/<id>_skill_<slot>.webp` (slot order = `skill_icon_<slot>` in `hero_skin.json`,
not the number in the icon file name) and `backgrounds/heroes/<detail_background>.webp`; the page falls back to
`A_UI_HeroDevelop_CharacterBase_Bg` when a hero's own backdrop is not extracted. When a hero is released, its preview
page disappears; add a redirect from `/heroes/upcoming/<id>` to `/heroes/<id>` in `public/_redirects`.

### Hero art: cropped vs. full
`public/heroes/<id>.webp` is the cropped portrait; cards and thumbs (`npm run build:hero-variants`) and the hero page
use it, and per-hero `imgY`/`cardImgY` are tuned to it. Art with extended, uncropped edges goes to
`public/heroes/full/<id>.webp` (the variant script ignores that folder) and is used only by the fullscreen
`/heroes/upcoming/<id>` page: upload it with `node scripts/upload-to-r2.mjs --force --exact heroes/full/<id>.webp`,
add the id to `FULL_ART` in `src/pages/heroes/upcoming/[id].astro` and bump `IMG_VERSION` there.
