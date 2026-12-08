# Roster Check (Alpha)

Page: `/roster-check` (noindex, labelled "Alpha version"). Players upload hero-list screenshots, the page recognises heroes on the device, the player confirms, and the roster plus recommendations are shown. Nothing is uploaded; the roster is stored in `localStorage` (`mi-roster-v1`, stage choice in `mi-roster-phase-v1`).

## Files

- `src/pages/roster-check.astro`: page, client script, review/roster/advice UI, bottom-sheet dialog.
- `src/styles/roster-check.css`: styles (`.rc-*`, tokens only).
- `src/utils/rosterRecognition.ts`: image recognition on raw RGBA buffers.
- `src/utils/relicTemplates.ts`: hex-packed relic glyph masks (levels 1/10/20/30).
- `src/utils/rosterTiers.ts`: tier list, labels, relic levels.
- `src/data/nav.ts`: nav entry "Roster Check (Alpha)".

## Recognition

1. Grid detection: 5 columns, card aspect 41:54, found via fill profiles.
2. Hero: masked per-channel ZNCC against windows of `/heroes/cards/<id>-240.webp`. Confidence "high" if score >= 0.55 and margin >= 0.08.
3. Tier: vote over the frame band colours. A gold element top left marks "+" tiers (Elite+, Exalted+).
4. Divine rank 0-5: fixed gem slots at the card bottom.
5. Relic level: binary glyph mask IoU with small shifts; a missing dark-blue shield means no relic. Levels stay at the step below until the next threshold (1, 10, 20, 30+).

Tier colours: purple = Elite, turquoise = Exalted, icy = Mythic. Exalted and Mythic cannot be separated by colour alone; the mapping was confirmed by the site owner. Legendary+/Epic+ and Rare/Rare+ are not auto-detected yet.

The player confirms or corrects every recognition. Duplicate heroes are ignored (confirmed first, then best score). The card level number is not read (456 on screens is the account level; "1" means not slotted).

Thresholds and templates were calibrated on one account. Validate on more screenshots.

## Recommendations (v1)

Shown below the roster. Stage picker Early (ch. 1-39), Midgame (40-54), Endgame (55+), estimated from the roster (any Divine or Relic 30+ -> Endgame; Exalted/Mythic or Relic 10+ -> Midgame; else Early), overridable.

- Focus five: top 5 owned heroes by score = PvE rating of the stage (D=1 .. S+=6, unrated 2.5) + investment (tier, Divine rank, relic level) + 0.4 for carries. Basis: Resonating Altar shares levels, top 5 set the level.
- Weak roster: fewer than 5 heroes rated B or better -> "summon more" with links to `/summon-calculator` and `/wishlist`. B-rated heroes count as fine for early play.
- Missing carries: Nut, Xuannv, Skadi, Zaojun, Bastet (plus Hladgunnr, Isis, Jingwei, Heracles, Nemesis at Early). A soft constant (`CARRIES`) in the page, no data file. Heroes cannot be wished for directly; the hint is to add them to the Wishlist (affects Epic summons per faction).
- Low priority: owned heroes rated D for the stage outside the top five.

## Game rules (checked in the Android client)

- Resonating Altar: unlocked via Odyssey 5-3; slotted Deities share levels, the top 5 set the Resonance Level; cap break at 300, +5 cap per Divine deity.
- Top-5 gap (`hero_upgrade.json` team_level): 0 below Lv.60, level-19 for 60-299, level for 300+; the in-game text says the gap cannot exceed 20.
- Deity Swap transfers Rarity, Level, Relics, Awakened Artifacts, Divinity.

## Open items

- Test the "summon more" box with a small early roster.
- Read the card level number.
- Hero Evolution page mislabels the turquoise tier as "Elite"; correct once the name is confirmed.
- Confirm Rare/Rare+ names, validate Epic/Legendary/Elite cards.
