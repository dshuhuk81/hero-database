#!/usr/bin/env python3
"""Export Divine Throne texts from the CN client for heroes that have no entry in src/data/divine-throne.json yet.

Writes src/data/divinethrone/throne-previews.json: per hero the CN throne id, open flag and CN open date,
seat name, title and the four milestone texts (levels 10/20/30/40) in Chinese. Only thrones that are open
in CN are exported. The client also holds draft texts for locked thrones (open: false, empty ex_skill);
those heroes have no throne in the game yet, so they are skipped.

Chinese text is the source; "en" and "de" are filled in by hand/translation and are kept across re-runs
(a translation is only dropped when its Chinese source text changed).

    tools/android/run.sh export_throne_texts.py --cn out/emu_pull/<date>_plain/x_cn [--global out/emu_pull/<date>_plain/x_global]

With --global, heroes whose throne is already open on Global are flagged with "globalOpen": true. A Global
throne with a future "time" is not open yet: "globalOpen" stays false and "globalOpenDate" holds the date.
Thrones that are locked in CN but scheduled on Global are exported too ("cnOpenDate": null).
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_upcoming_heroes import load_chunks  # noqa: E402

REPO = Path(__file__).resolve().parents[3]
HEROES_DIR = REPO / "src" / "data" / "heroes"
RELEASED_PATH = REPO / "src" / "data" / "divine-throne.json"
OUT_PATH = REPO / "src" / "data" / "divinethrone" / "throne-previews.json"
LEVELS = [10, 20, 30, 40]
TRANSLATED = ("en", "de")


def clean(text):
    """Drop the client's <color=...> markup, keep line breaks."""
    return re.sub(r"</?color[^>]*>", "", text or "").strip()


def site_ids_by_game_id():
    out = {}
    for path in sorted(HEROES_DIR.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("heroID"):
            out[str(data["heroID"])] = data["id"]
    return out


def keep_translation(entry, previous):
    """Copy en/de from the previous export while the Chinese source is unchanged."""
    if previous and previous.get("zh") == entry["zh"]:
        for locale in TRANSLATED:
            if previous.get(locale):
                entry[locale] = previous[locale]
    return entry


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--cn", required=True, help="unpacked CN pull, e.g. out/emu_pull/<date>_plain/x_cn")
    parser.add_argument("--global", dest="global_dir", help="unpacked Global pull, to flag thrones open there")
    args = parser.parse_args()

    cn = Path(args.cn)
    detail = json.loads((cn / "client" / "config" / "throne_equip" / "throne_equip_detail.json").read_text(encoding="utf-8"))
    lang = load_chunks(str(cn / "ZH_CN"))

    global_detail = {}
    if args.global_dir:
        global_detail = json.loads(
            (Path(args.global_dir) / "client" / "config" / "throne_equip" / "throne_equip_detail.json").read_text(encoding="utf-8")
        )

    released = {str(h["captureHeroId"]) for h in json.loads(RELEASED_PATH.read_text(encoding="utf-8"))["heroes"]}
    site_ids = site_ids_by_game_id()
    previous = {}
    if OUT_PATH.exists():
        previous = {h["heroId"]: h for h in json.loads(OUT_PATH.read_text(encoding="utf-8")).get("heroes", [])}

    heroes, skipped = [], []
    for game_id, row in sorted(detail.items(), key=lambda item: int(item[0]) if item[0].isdigit() else 0):
        if not game_id.isdigit() or int(game_id) > 9999 or game_id in released:
            continue
        global_row = global_detail.get(game_id, {})
        # a throne that is still locked in CN is kept when Global already schedules it (open + time)
        if not row.get("open") and not (global_row.get("open") and global_row.get("time")):
            skipped.append(f"{game_id} {row.get('desc', '')} (locked in CN)")
            continue
        site_id = site_ids.get(game_id)
        if not site_id:
            skipped.append(f"{game_id} {row.get('desc', '')}")
            continue
        milestones = [clean(lang.get(f"tid#SkillDes_{game_id}7{index}", "")) for index in range(1, 5)]
        if not any(milestones):
            skipped.append(f"{game_id} {row.get('desc', '')} (no texts)")
            continue
        prev = previous.get(site_id, {})
        prev_levels = {m["level"]: m for m in prev.get("milestones", [])}
        heroes.append({
            "heroId": site_id,
            "gameId": int(game_id),
            "cnOpenDate": (row.get("time") or "")[:10] or None,
            "globalOpen": bool(global_row.get("open") and not global_row.get("time")) if global_detail else None,
            "globalOpenDate": (global_row.get("time") or "")[:10] or None,
            "throneAssetId": prev.get("throneAssetId"),
            "seatName": keep_translation({"zh": clean(lang.get(f"tid#THRONE_EQUIPName{game_id}", ""))}, prev.get("seatName")),
            "subtitle": keep_translation({"zh": clean(lang.get(f"tid#Heroclass_{game_id}", ""))}, prev.get("subtitle")),
            "milestones": [
                keep_translation({"level": level, "zh": text}, prev_levels.get(level))
                for level, text in zip(LEVELS, milestones)
            ],
        })

    doc = {
        "schemaVersion": 1,
        "source": f"CN client config {cn.parent.name}",
        "notes": [
            "Generated by tools/android/scripts/export_throne_texts.py; zh is the client source text.",
            "en and de are translations of the Chinese text, skill names follow the Global client where it has them.",
            "Only thrones open in the CN client are listed; throneAssetId is set by hand once the art is on R2.",
        ],
        "heroes": heroes,
    }
    OUT_PATH.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT_PATH.relative_to(REPO)} ({len(heroes)} heroes)")
    for line in skipped:
        print(f"  skipped {line}")


if __name__ == "__main__":
    main()
