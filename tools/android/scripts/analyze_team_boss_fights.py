#!/usr/bin/env python3
"""Group saved Team Boss fights by boss/day and team build and compare them.

Reads fights/session_teamboss_*/fight_*/summary.json (written by extract_team_boss_fight.py). Fights with the
same boss and day are grouped by build (same heroes in the same order with the same evolution and exclusive
gear level). Per build it prints the number of fights, median and range of the damage the game shows, the
berserk level reached, the duration and each hero's median share of the damage.

The same team varies a lot between fights (seed), so a single fight says little. Builds with fewer than
--min-fights fights are marked, and two builds are only called different when the fight ranges do not overlap.

Usage:
  python3 -I scripts/analyze_team_boss_fights.py [--fights DIR] [--data team_boss.global.json] [--min-fights 3] [--json]
"""
from __future__ import annotations

import argparse
import json
import statistics
from collections import defaultdict
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
SCALE = 1024


def load_fights(fights_dir: Path) -> list[dict]:
    fights = []
    for path in sorted(fights_dir.glob("session_teamboss_*/fight_*/summary.json")):
        summary = json.loads(path.read_text(encoding="utf-8"))
        summary["_path"] = str(path.parent)
        fights.append(summary)
    return fights


def displayed(summary: dict) -> int:
    value = summary.get("totalDamageDisplayed")
    return value if value is not None else summary["totalDamage"] // SCALE


def hero_displayed(hero: dict) -> int:
    value = hero.get("damageDealtDisplayed")
    return value if value is not None else hero["damageDealt"] // SCALE


def build_key(summary: dict) -> tuple:
    return tuple((h["heroGameId"], h.get("evolution"), h.get("exclusiveEquipLevel")) for h in summary["team"])


def thresholds(data: dict | None) -> dict[tuple[int, int], list[int]]:
    if not data:
        return {}
    return {
        (phase["activeId"], day["day"]): [row[0] for row in day["berserk"]]
        for phase in data["phases"]
        for day in phase["days"]
    }


def berserk_level(ladder: list[int] | None, damage: int):
    return sum(1 for value in ladder if value <= damage) if ladder else None


def hero_names() -> dict[int, str]:
    try:
        mapping = json.loads((REPO / "src/data/game_id_mapping.json").read_text(encoding="utf-8"))
        heroes = json.loads((REPO / "src/data/all_heroes_db.json").read_text(encoding="utf-8"))
    except OSError:
        return {}
    names = {}
    for site_id, entry in mapping.items():
        gid = entry.get("game_hero_id")
        if gid and not entry.get("alias_of") and site_id in heroes:
            names[gid] = heroes[site_id]["name"]
    return names


def analyze(fights: list[dict], ladders: dict, min_fights: int) -> list[dict]:
    groups: dict[tuple, dict[tuple, list[dict]]] = defaultdict(lambda: defaultdict(list))
    for fight in fights:
        groups[(fight["activeId"], fight["day"], fight["boss"]["heroGameId"])][build_key(fight)].append(fight)

    result = []
    for (active_id, day, boss), builds in sorted(groups.items()):
        ladder = ladders.get((active_id, day))
        entries = []
        for key, items in builds.items():
            damages = [displayed(f) for f in items]
            shares = []
            for index in range(len(key)):
                shares.append(statistics.median(f["team"][index]["damageShare"] for f in items))
            entries.append({
                "heroes": [{"heroGameId": k[0], "evolution": k[1], "exclusiveEquipLevel": k[2], "medianShare": s}
                           for k, s in zip(key, shares)],
                "fights": len(items),
                "enough": len(items) >= min_fights,
                "damage": {"median": int(statistics.median(damages)), "min": min(damages), "max": max(damages)},
                "berserk": {"min": berserk_level(ladder, min(damages)), "max": berserk_level(ladder, max(damages))},
                "durationMedian": round(statistics.median(f["durationSeconds"] for f in items), 1),
                "fightIds": [Path(f["_path"]).name for f in items],
            })
        entries.sort(key=lambda e: e["damage"]["median"], reverse=True)
        verdicts = []
        for better, worse in zip(entries, entries[1:]):
            if not (better["enough"] and worse["enough"]):
                verdicts.append("too few fights to compare")
            elif better["damage"]["min"] > worse["damage"]["max"]:
                verdicts.append("clearly better (ranges do not overlap)")
            else:
                verdicts.append("ranges overlap, difference not reliable")
        result.append({"activeId": active_id, "day": day, "boss": boss, "builds": entries, "verdicts": verdicts})
    return result


def fmt(value: int) -> str:
    for suffix, size in (("B", 10**9), ("M", 10**6), ("K", 10**3)):
        if value >= size:
            return f"{value / size:.1f}".rstrip("0").rstrip(".") + suffix
    return str(value)


def print_report(report: list[dict], names: dict[int, str]) -> None:
    name = lambda gid: names.get(gid, f"#{gid}")
    for group in report:
        print(f"\nBoss {name(group['boss'])}, phase id {group['activeId']}, day {group['day']}")
        for index, build in enumerate(group["builds"], start=1):
            damage, berserk = build["damage"], build["berserk"]
            level = "" if berserk["min"] is None else f", Berserk {berserk['min']}-{berserk['max']}"
            flag = "" if build["enough"] else "  (too few fights)"
            print(f"  Build {index}: {build['fights']} fights, median {fmt(damage['median'])} "
                  f"(range {fmt(damage['min'])} - {fmt(damage['max'])}){level}, {build['durationMedian']}s{flag}")
            team = ", ".join(f"{name(h['heroGameId'])} evo {h['evolution']}/{h['exclusiveEquipLevel']} {h['medianShare']:.0%}"
                             for h in build["heroes"])
            print(f"           {team}")
            if index <= len(group["verdicts"]):
                print(f"           vs next build: {group['verdicts'][index - 1]}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--fights", type=Path, default=REPO / "fights")
    ap.add_argument("--data", type=Path, default=REPO / "src/data/generated/team_boss.global.json",
                    help="team_boss.global.json for the berserk ladder (optional)")
    ap.add_argument("--min-fights", type=int, default=3)
    ap.add_argument("--json", action="store_true", help="print machine-readable JSON instead of text")
    args = ap.parse_args()

    fights = load_fights(args.fights)
    if not fights:
        raise SystemExit(f"no fights under {args.fights}; run extract_team_boss_fight.py --watch first")
    data = json.loads(args.data.read_text(encoding="utf-8")) if args.data.exists() else None
    report = analyze(fights, thresholds(data), args.min_fights)
    if args.json:
        print(json.dumps(report, indent=1))
    else:
        print(f"{len(fights)} fights")
        print_report(report, hero_names())


if __name__ == "__main__":
    main()
