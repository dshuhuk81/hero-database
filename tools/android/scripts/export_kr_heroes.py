#!/usr/bin/env python3
"""Export KR-client attributes and Korean skill texts for heroes that exist only in the Korean client.

Same output shape as export_upcoming_heroes.py (src/data/upcoming-heroes/<site id>.json), but the source text is
Korean ("ko" fields instead of "zh") and "source.client" is "kr". English ("en") fields are filled in by hand and
kept across re-runs (reset only when the Korean source text changed).

Heroes are taken from src/data/heroes/*.json with "client": "kr" and a "heroID".

    tools/android/run.sh export_kr_heroes.py --kr out/emu_pull/<date>_kr_plain/x_kr [--pull-name <date>_kr]

The KR pull must be unpacked (unpack_config.py): <kr>/client/config/hero_detail.json, <kr>/skill_detail and <kr>/KO_KR.
"""
import argparse
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_upcoming_heroes import HEROES_DIR, KIND_BY_TYPE, OUT_DIR, REPO, derive_stats, load_chunks  # noqa: E402


def kr_heroes():
    heroes = []
    for path in sorted(HEROES_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("client") == "kr" and data.get("heroID"):
            heroes.append((data["id"], int(data["heroID"])))
    return heroes


def build_skills(hero, skills, lang, previous):
    result = []
    old = {s["slot"]: s for s in (previous or {}).get("skills", [])}
    for slot_key in sorted(hero.get("skill", {}), key=int):
        levels = sorted(hero["skill"][slot_key], key=lambda pair: pair[0])
        rows = [skills[str(skill_id)] for skill_id, _ in levels]
        base = rows[0]
        slot = int(slot_key)
        upgrades = [{"level": index + 2, "ko": lang.get(row["des"], "")} for index, row in enumerate(rows[1:])]
        entry = {
            "slot": slot,
            "kind": KIND_BY_TYPE.get(base.get("type"), "skill"),
            "ko": {"name": lang.get(base["name"], ""), "description": lang.get(base["des"], "")},
            "upgrades": upgrades,
        }
        prev = old.get(slot)
        if prev and prev.get("ko") == entry["ko"]:
            entry["en"] = prev.get("en")
            for upgrade, prev_up in zip(upgrades, prev.get("upgrades", [])):
                if prev_up.get("ko") == upgrade["ko"] and prev_up.get("en"):
                    upgrade["en"] = prev_up["en"]
        result.append(entry)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--kr", required=True, help="unpacked KR pull (the x_kr folder)")
    parser.add_argument("--pull-name", help="label stored in the files, default: parent folder name")
    args = parser.parse_args()

    kr = Path(args.kr).resolve()
    pull_name = args.pull_name or kr.parent.name
    hero_detail = json.loads((kr / "client" / "config" / "hero_detail.json").read_text(encoding="utf-8"))
    skills = load_chunks(str(kr / "skill_detail"))
    lang = load_chunks(str(kr / "KO_KR"))
    skins = json.loads((kr / "client" / "config" / "hero_skin.json").read_text(encoding="utf-8"))
    skins = [skin for skin in skins.values() if isinstance(skin, dict)]
    ex_equip = json.loads((kr / "client" / "config" / "ex_equip" / "ex_equip_detail.json").read_text(encoding="utf-8"))
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    missing = []
    for site_id, game_id in kr_heroes():
        hero = hero_detail.get(str(game_id))
        if not hero or not hero.get("skill"):
            missing.append(site_id)
            continue
        target = OUT_DIR / f"{site_id}.json"
        previous = json.loads(target.read_text(encoding="utf-8")) if target.exists() else None
        attr_base = hero.get("attr_base", {})
        doc = {
            "id": site_id,
            "gameId": game_id,
            "source": {"client": "kr", "pull": pull_name},
            "koName": lang.get(hero.get("name", ""), ""),
            "attrBase": {k: v for k, v in attr_base.items() if k != "__m"},
            "stats": derive_stats(attr_base),
            "skills": build_skills(hero, skills, lang, previous),
        }
        default_skin = min((s for s in skins if s.get("hero") == game_id), key=lambda s: s["id"], default=None)
        if default_skin:
            doc["art"] = {
                "skillIcons": {str(slot): default_skin.get(f"skill_icon_{slot}") for slot in (1, 2, 3, 4) if default_skin.get(f"skill_icon_{slot}")},
                "detailBackground": os.path.splitext(os.path.basename(default_skin.get("detail_background") or ""))[0] or None,
                "relicIcon": default_skin.get("ex_equip_skill_icon"),
            }
        relic_row = ex_equip.get(str(game_id))
        if relic_row and relic_row.get("ex_skill"):
            rows = [skills[str(skill_id)] for skill_id in relic_row["ex_skill"] if str(skill_id) in skills]
            prev_relic = (previous or {}).get("relic") or {}
            relic = {
                "ko": {"name": lang.get(f"tid#ExEquipName{game_id}", ""), "skillName": lang.get(rows[0]["name"], "") if rows else ""},
                "levels": [{"level": index + 1, "ko": lang.get(row["des"], "")} for index, row in enumerate(rows)],
            }
            if prev_relic.get("ko") == relic["ko"] and prev_relic.get("en"):
                relic["en"] = prev_relic["en"]
            for level, prev_level in zip(relic["levels"], prev_relic.get("levels", [])):
                if prev_level.get("ko") == level["ko"] and prev_level.get("en"):
                    level["en"] = prev_level["en"]
            doc["relic"] = relic
        target.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"wrote {target.relative_to(REPO)} ({len(doc['skills'])} skills)")
    if missing:
        print("not in this KR pull (nothing written): " + ", ".join(missing), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
