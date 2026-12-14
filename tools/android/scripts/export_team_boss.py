#!/usr/bin/env python3
"""Export the Team Boss rotation of the Global client to out/site_data/team_boss.global.json.

Per phase (active_id 20130000N) and day 1..5: boss hero (game id), battle id, the daily effect
(client text, affected races), the boss base values (level, evolution, hp_coef, buff types) and the
berserk ladder (damage threshold and boss ATK/DEF gains per level).

Sources (all from one pull of the Global client):
  <plain>/x_global/client/config/active/active_team_boss/*.json   from unpack_config.py
  <plain>/x_global/client/config/battle/prebattle_effect.json
  <plain>/x_global/client/config/hero_race.json
  <plain>/global/deflate_config_en_us.zip                          English client texts (raw Deflate chunks)
  <lua>/NewConfig/stage_battle.lua, buff.lua                       optional; needs the "lupa" package.
                                                                   Without it the "boss" block is null.
  out/site_data/events.global.json                                 optional; adds start/end per phase

Phases whose boss list equals the previous or next phase are client placeholders and are skipped.

Usage:
  python3 -I scripts/export_team_boss.py out/emu_pull/20261214_plain [--lua out/emu_pull/20261214_lua/x_lua_scripts_datacenter]
                                         [--events out/site_data/events.global.json] [--out out/site_data/team_boss.global.json]
lupa is optional; run with an interpreter that has it to fill the "boss" block.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
import zlib
from datetime import datetime, timezone
from pathlib import Path

DAYS = 5


def load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def english_texts(zip_path: Path) -> dict[str, str]:
    texts: dict[str, str] = {}
    pair = re.compile(r'\["((?:tid#)?[A-Za-z_0-9]+)","((?:[^"\\]|\\.)*)"\]')
    with zipfile.ZipFile(zip_path) as z:
        for name in z.namelist():
            if name.endswith("/"):
                continue
            raw = z.read(name)
            try:
                text = zlib.decompress(raw, -15).decode("utf-8", "replace")
            except zlib.error:
                continue
            for key, value in pair.findall(text):
                texts[key] = json.loads(f'"{value}"')
    return texts


def lua_boss_blocks(lua_dir: Path | None, battle_ids: set[int]):
    """battle_id -> boss block from stage_battle.lua, or {} when lupa/Lua is unavailable."""
    if not lua_dir:
        return {}, {}
    try:
        import lupa
        from lupa import LuaRuntime
    except ImportError:
        print("note: lupa not installed, boss base values are skipped", file=sys.stderr)
        return {}, {}
    rt = LuaRuntime(unpack_returned_tuples=True)

    def conv(obj, depth=0):
        if lupa.lua_type(obj) == "table":
            return {str(k): conv(v, depth + 1) for k, v in obj.items()} if depth < 6 else None
        return obj

    stage = rt.execute((lua_dir / "NewConfig/stage_battle.lua").read_text(encoding="utf-8"))
    buff = rt.execute((lua_dir / "NewConfig/buff.lua").read_text(encoding="utf-8"))
    bosses, buff_types = {}, {}
    for bid in battle_ids:
        block = stage[bid]
        if block is None:
            continue
        data = conv(block)
        monsters = [m for m in (data.get("monster") or {}).values() if m]
        bosses[bid] = {"attrs": data.get("monster_attrs"), "monster": monsters[0] if monsters else None}
        for b in (monsters[0] or {}).get("buffs", {}).values() if monsters else []:
            entry = buff[b]
            buff_types[b] = entry["type"] if entry is not None else None
    return bosses, buff_types


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("plain", type=Path, help="unpack_config.py output, e.g. out/emu_pull/20261214_plain")
    ap.add_argument("--lua", type=Path, help="unpacked lua_scripts_datacenter folder (contains NewConfig/)")
    ap.add_argument("--events", type=Path, default=Path("out/site_data/events.global.json"))
    ap.add_argument("--out", type=Path, default=Path("out/site_data/team_boss.global.json"))
    args = ap.parse_args()

    cfg = args.plain / "x_global/client/config"
    tb = cfg / "active/active_team_boss"
    daily = {int(k): v for k, v in load(tb / "team_boss_daily_battle.json").items() if k != "__m"}
    rage_rows = [v for v in load(tb / "team_boss_rage.json").values() if isinstance(v, dict) and "active_day" in v]
    effects = load(cfg / "battle/prebattle_effect.json")
    races = load(cfg / "hero_race.json")
    en = english_texts(args.plain / "global/deflate_config_en_us.zip")

    phases = sorted(daily)
    bosses_of = {a: [daily[a][str(d)]["hero_id"] for d in range(1, DAYS + 1)] for a in phases}
    real = [
        a for i, a in enumerate(phases)
        if not ((i > 0 and bosses_of[a] == bosses_of[phases[i - 1]])
                or (i + 1 < len(phases) and bosses_of[a] == bosses_of[phases[i + 1]]))
    ]

    battle_ids = {daily[a][str(d)]["battle_id"] for a in real for d in range(1, DAYS + 1)}
    boss_blocks, buff_types = lua_boss_blocks(args.lua, battle_ids)

    dates = {}
    if args.events.exists():
        for e in load(args.events).get("events", []):
            if e.get("series") == "team_boss":
                dates[e["id"]] = (e.get("start"), e.get("end"))

    rage_by = {}
    for r in sorted(rage_rows, key=lambda r: r["id"]):
        rage_by.setdefault((r["active_id"], r["active_day"]), []).append(
            [r["damage"], r["atk_add"], r["armor_add"], r["antimag_add"], r["damage_counter"]]
        )

    out_phases = []
    for index, active_id in enumerate(real, start=1):
        days = []
        for day in range(1, DAYS + 1):
            row = daily[active_id][str(day)]
            effect_id = (row.get("prebattle_effect_id") or [None])[0]
            effect = effects.get(str(effect_id)) if effect_id else None
            race_ids = [t["param"] for t in (effect or {}).get("target", []) if t.get("logic") == "Race"]
            block = boss_blocks.get(row["battle_id"])
            monster = (block or {}).get("monster")
            days.append({
                "day": day,
                "bossGameId": row["hero_id"],
                "battleId": row["battle_id"],
                "effect": None if not effect else {
                    "id": effect_id,
                    "textKey": effect.get("desc"),
                    "text": en.get(effect.get("desc")),
                    "raceIds": race_ids,
                    "races": [en.get(races[str(r)]["name"]) for r in race_ids if str(r) in races],
                },
                "boss": None if not monster else {
                    "level": monster.get("lv"),
                    "evolution": monster.get("evo"),
                    "exclusiveEquipLevel": monster.get("exclusive_equip_level"),
                    "hpCoef": (block["attrs"] or {}).get("hp_coef"),
                    "dpsCoef": (block["attrs"] or {}).get("dps"),
                    "buffTypes": sorted({buff_types.get(b) for b in (monster.get("buffs") or {}).values() if buff_types.get(b)}),
                },
                "berserkColumns": ["damage", "atkAdd", "armorAdd", "antimagAdd", "damageCounter"],
                "berserk": rage_by.get((active_id, day), []),
            })
        start, end = dates.get(active_id, (None, None))
        out_phases.append({"phase": index, "activeId": active_id, "start": start, "end": end, "days": days})

    result = {
        "generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "client": "GLOBAL",
        "teamPlayerNum": load(tb / "team_boss.json")[str(real[0])]["team_player_num"] if real else None,
        "dayTitle": en.get("TEAM_BOSS_PRE_BATTLE_EFFECT_TXT"),
        "berserkText": {"title": en.get("tid#World_Boss_Battle_Tile"), "desc": en.get("tid#World_Boss_Battle_Desc")},
        "phases": out_phases,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(result, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(f"{len(out_phases)} phases (of {len(phases)} in the client), wrote {args.out}")


if __name__ == "__main__":
    main()
