# Hero Combat Capture

`hero_combat_capture.py` records engine events from a live Motto Immortal fight. `combat_analysis.py` converts the raw events into an evidence report focused on combat flow, missing actions, and two-way hero relationships.

## Outputs

Each capture creates `fights/<hero>_<timestamp>/` containing:

- `capture_manifest.json`: test conditions and capture identity
- `events.jsonl`: immutable raw event evidence
- `HERO_ANALYSIS.json`: complete structured analysis and timeline
- `HERO_GUIDE.md`: readable guide-oriented analysis
- `EXPERIMENT_COMPARISON.md`: generated after the second run of a named experiment
- `ANALYSIS_ERROR.txt`: only present when analysis failed; raw events remain usable

The report labels direct observations separately from strong inference, observed opportunity, unknown evidence, and censored observations.

## Setup (2026-10-30)

Python with Frida lives in the Android workspace (`~/Downloads/Sites/android/.venv-arm`, frida 17.24.3). The frida-server binary is in `~/Downloads/Sites/android/tools/frida/` and must run as root on the emulator; it does not survive every emulator crash.

```bash
ADB=~/Library/Android/sdk/platform-tools/adb
$ADB root
$ADB push ~/Downloads/Sites/android/tools/frida/frida-server-17.24.3-android-arm64 /data/local/tmp/frida-server   # only if missing
$ADB shell 'chmod 755 /data/local/tmp/frida-server; (nohup /data/local/tmp/frida-server >/dev/null 2>&1 &)'
PY=~/Downloads/Sites/android/.venv-arm/bin/python
RT="--runtime-root $HOME/Downloads/Sites/android/capture_root"
```

Battle values are fixed-point (×1024). `events.jsonl` stays raw; `capture_manifest.json` records `fixed_point_one` and the analysis converts.

## Session capture (recommended)

Start once, then play normally. Every fight is written to its own folder with the detected mode, stage, RNG seed and result:

```bash
$PY hero_combat_capture.py charon --session $RT
# FIGHT 1: stage 5042 -> victory (5536 events) -> fights/session_charon_<time>/01_stage_5042
```

Stop with `q` + Enter or Ctrl-C. Repeatable fixed-opponent fights for A/B tests: `friend_battle` (mode 63).

## Capture context: build, profile and gaps

Knowledge claims can only become `supported` when the context of each fight is known (see `docs/audits/combat-knowledge.md`). The capture fills it like this:

- **Client build:** read from the device with `adb shell dumpsys package <package>` (`versionName (versionCode)`). `--client-build` overrides it. The manifest records `client_build_source` (`adb` or `cli`). Caveat: on 2026-12-11 the Global APK reported `1.3.25 (1102719)` while earlier handoffs name "Global 2.3.8"; the APK version may differ from the version shown in game, and in-game resource updates may not change it. Until that is clarified, pass the in-game version with `--client-build` if it matters for a comparison.
- **Hero development:** level and `evo` per unit come from the combat snapshots; nothing to enter. `evo` is kept as a raw value.
- **Relic (since 2026-12-11):** the lineup probe reads `heroData.exclusive_equip_level` (the relic, called exclusive equipment in the client) and resolves it with the client's own config, as `ExEquipModifier_Model:spawn` does: `ex_equip_upgrade[upgrade].skill_level` is the relic tier 1-4 (the site's `relic` / `upgrades.level2-4`), `ex_equip_detail[heroId].ex_skill[tier]` the skill added in battle. `PLAYER_LINEUP` carries `relic_level`, `relic_tier`, `relic_skill` (tier 0 = no relic), plus raw `hero_evo`, `hero_lv`, `hero_clv`, `hero_combat`, `server_skills` and `talent_ids`. Throne and divination have no field in the battle data; their meaning in `server_skills`/`talent_ids` is not established. A measured relic takes precedence over the profile.
- **Investment (since 2026-12-11):** the probe also dumps the server input of the fight. `HERO_INPUT` rows are written once per team when the camp avatar is created: one row for the team totem (`{level,totem_id}`) and one `team_member` row per hero, keyed by the battle instance id that later rows carry as `instance`. A member holds `equips` (four slots; ids 130301-130304 are `equip_detail` entries, shown as artifacts in the game, with `lv` and `race` kept raw), `exclusive_equip_level` (the relic), `throne_equip_level`, `skill`, `attrs`, `evo`, `clv`. Confirmed live with Heqet: relic 30, four artifacts at level 5, throne 0. Not readable: the awakened effects of artifacts (`affix` is empty and no other field carries them), so they stay a profile entry. The meaning of `race` (suit) and of the team totem versus the per-hero throne is a reading, not verified. The pilot exposes this as `context.hero_input` (per pilot hero, only when a snapshot instance matches) and `context.totem`.
- **Profile:** values the recording cannot read (relics, investment, Auto/Manual) come from a local profile, by default `fights/profile.json` (gitignored, override with `--profile`). Every capture copies it into the manifest with its SHA-256 and modification time, so later edits do not rewrite old fights. Keys under `heroes` are the slugs from `src/data/heroes/` (for Heqet: `heket`). Use `null` for anything you do not know; do not guess. `relic` may be a string or an object, whatever describes the in-game state unambiguously.

```json
{
  "account": { "automation": null },
  "heroes": {
    "heket": { "relic": null, "investment": null, "notes": null },
    "venus": { "relic": null, "investment": null, "notes": null }
  }
}
```

- **Gaps:** every missing value is listed in `context_gaps` in the manifest and printed as a warning at start (for example `client_build`, `profile`, `automation`, `heroes.heket.relic`). The capture still runs.

## Mechanics report across fights

```bash
$PY hero_combat_capture.py charon --hero-report $RT
# -> fights/reports/charon_mechanics.md
```

Skill names come from `tools/android/scripts/data/battle_skill_labels.json`. Add a hero there once its skill slots are confirmed from a fight.

## Before a fight

Start the game and navigate to the formation or pre-battle screen. Run the capture command and wait for:

```text
READY TO WATCH FIGHT — start battle now.
```

Start only one fight. Stop with `q` + Enter or Ctrl-C after the result screen appears.

## Single capture

```bash
python3 hero_combat_capture.py zaojun \
  --mode pve \
  --stage "Tower 123" \
  --opponent "enemy formation fingerprint" \
  --lineup "Tank,Zaojun,Support A,Support B,Utility" \
  --formation "slot and position notes" \
  --investment "Zaojun D5/R4; team preset A" \
  --automation auto \
  --result victory \
  --client-build "version/build" \
  --expect "Which ally contributes the most stored resource?" \
  --expect "Does the bond move after its recipient dies?"
```

`--runtime-root` defaults to an automatically detected sibling `android` workspace when the extraction folders are not in this repository. Set `MOTTO_CAPTURE_RUNTIME_ROOT` or pass `--runtime-root` to override it.

## Controlled experiments

Variant names are arbitrary. Use the same experiment name and change only the intended condition.

```bash
python3 hero_combat_capture.py zaojun \
  --package com.tencent.tmgp.seayoo.zero
  --experiment zaojun-target-count 
  --variant single-target --repeat 1 \
  --vary stage 
  --vary opponent \
  --mode pve 
  --stage "Mindsea Boss" 
  --opponent "Demonic Horse" \
  --lineup "same lineup" 
  --formation "same formation" 
  --automation auto

python3 hero_combat_capture.py zaojun \
  --package com.tencent.tmgp.seayoo.zero
  --experiment zaojun-target-count 
  --variant five-target --repeat 1 \
  --vary stage 
  --vary opponent \
  --mode pve 
  --stage "Wave X" 
  --opponent "Wave X" \
  --lineup "same lineup" 
  --formation "same formation" 
  --automation auto
```

Use `--vary` to declare the manifest field intentionally changed by the experiment. Use at least three repeats per variant when RNG or target movement can materially change the result. A comparison is causal only when every field except the declared variable is controlled. The report calls out missing or unintended differences.

Useful Zaojun experiments include:

- `zaojun-target-count`: single target versus five targets
- `zaojun-spacing`: grouped versus separated enemies
- `zaojun-pve-controlled`: repeat the same PvE encounter with an identical Zaojun team, formation, investment, automation setting, and opponent; compare survival, first-Ultimate timing, completed Ultimates, resource committed per Ultimate, damage, healing, and target coverage
- `zaojun-pvp-burst-control`: repeat a controlled PvP matchup against early burst and control; record whether Zaojun reaches full Energy, begins and completes her Ultimate, survives the opening, and receives enough direct support for a follow-up cast
- `zaojun-bond-death`: bond recipient survives versus dies early
- `zaojun-control`: same opponent without versus with an early control window; distinguish whether control cancels the Ultimate, pauses its execution, delays its start, prevents remaining projectiles, or allows already-launched projectiles to land
- `zaojun-cooldown`: identical setup with controlled Haste/Cooldown differences
- `zaojun-food-formula`: vary only the candidate max-HP owner

## Rebuild or compare old captures

```bash
python3 hero_combat_capture.py --analyze fights/zaojun_YYYYMMDD_HHMMSS

python3 hero_combat_capture.py \
  --compare fights/run_one fights/run_two fights/run_three \
  --out fights/zaojun_comparison
```

## Evidence limits

- Calculator output is not settlement damage or effective HP loss.
- A skill-end callback does not prove every projectile or delayed effect landed.
- Missing events are unknown unless an explicit expected-event rule applies.
- Buff application does not prove full uptime or quantify prevented damage.
- Allied Energy spending is an observed opportunity; mechanic-state evidence is needed to prove conversion.
- New captures record attacker and victim ATK/max-HP candidates around Zaojun's Food Offering feature. Formula ownership still requires matching those operands to constructed damage or a controlled stat-isolation test.
- Partner recommendations require repeated controlled recordings plus verified skill implementation; one strong fight is not proof of a best team.
