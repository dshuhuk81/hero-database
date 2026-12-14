#!/usr/bin/env python3
"""Extract Team Boss fights from the Global client's Sentry breadcrumb log on the emulator.

When a Team Boss fight ends, the client opens the settlement window and logs its complete params
(including the player's own battleData: team, stats per hero, boss) into
/data/data/<pkg>/cache/sentry/*/.scope-cache/breadcrumbs.json. Sentry keeps only the last 100 log entries in
that file, so the fight is pushed out again after roughly two minutes of normal play. Start the script with
--watch BEFORE the fight; it polls the file and saves every fight as soon as it appears. Needs a rooted
emulator (adb pull from /data/data).

Per fight it writes, below <out>/session_teamboss_<YYYYMMDD>/fight_<HHMMSS>/ (UTC time of the log entry):
  battle_data.json   settlement params, account name, uid and avatar removed
  summary.json       phase/day/boss, duration, damage per hero (atk = dealt, defense = taken, cure = healed);
                     raw values are x1024, the "...Displayed" fields are what the game shows
Fights that already exist are skipped, so the script can be run repeatedly. Only the player's own fight is
in the log (not the teammates').

Usage:
  python3 -I scripts/extract_team_boss_fight.py --watch [--interval 3] [--out DIR] [--pkg PACKAGE]   (Ctrl-C to stop)
  python3 -I scripts/extract_team_boss_fight.py [--file breadcrumbs.json]                              (one pass)
Default --out is <repo>/fights (gitignored).
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

# Battle numbers in the log are fixed point (x1024), e.g. Theocracy 51200 = 50. The game shows value / 1024,
# and the berserk thresholds in the config are in those displayed units.
SCALE = 1024
ADB = str(Path.home() / "Library/Android/sdk/platform-tools/adb")
DEFAULT_PKG = "com.goatgames.mot.gb.gp"
REPO = Path(__file__).resolve().parents[3]
MARKER = '[execFromLua] UI.openWnd(["UITeamBossSettlement",'
DECODER = json.JSONDecoder()


def adb(*args: str) -> str:
    result = subprocess.run([ADB, *args], capture_output=True, text=True)
    if result.returncode:
        sys.exit(f"adb {' '.join(args)} failed: {(result.stderr or result.stdout).strip()}")
    return result.stdout.strip()


def pull_breadcrumbs(pkg: str, target: Path) -> None:
    found = adb("shell", f"ls /data/data/{pkg}/cache/sentry/*/.scope-cache/breadcrumbs.json").splitlines()
    if not found:
        sys.exit("no breadcrumbs.json found on the device (is the emulator rooted and the game installed?)")
    adb("pull", found[0].strip(), str(target))


def settlement_entries(data: bytes):
    """Yield (timestamp, params) for every Team Boss settlement logged in the ring buffer."""
    text = data.decode("utf-8", "replace")
    start = 0
    while (index := text.find('{"timestamp":"', start)) != -1:
        start = index + 1
        try:
            entry, _ = DECODER.raw_decode(text, index)
        except json.JSONDecodeError:
            continue  # cut off by the ring buffer wrap-around
        message = entry.get("message", "")
        if not message.startswith(MARKER):
            continue
        try:
            params, _ = DECODER.raw_decode(message, len(MARKER))
        except json.JSONDecodeError:
            continue
        yield entry["timestamp"], params


def anonymize(params: dict) -> dict:
    user = params["battleData"]["common"]["attacker_user"]
    uid, name = str(user.get("uid", "")), user.get("name", "")

    def walk(node):
        if isinstance(node, dict):
            return {walk(key): walk(value) for key, value in node.items()}
        if isinstance(node, list):
            return [walk(item) for item in node]
        if isinstance(node, str):
            if uid:
                node = node.replace(uid, "UID")
            return node.replace(name, "PLAYER") if name else node
        return node

    clean = walk(params)
    clean["battleData"]["common"]["attacker_user"].update({"uid": 0, "avatar": "", "frame": 0})
    return clean


def summarize(timestamp: str, params: dict) -> dict:
    data = params["battleData"]
    common = data["common"]
    rnd = data["output"]["rounds"][0]
    heroes, stats = rnd["attacker_team"]["heros"], rnd["attacker_stats"]
    boss_oid = next(iter(rnd["defender_team"]["heros"]))
    boss = rnd["defender_team"]["heros"][boss_oid]
    boss_stats = rnd["defender_stats"][boss_oid]
    total = sum(stat["atk"] for stat in stats.values())
    team = []
    for oid in rnd["attacker_team"]["team"]:
        if oid not in heroes:
            continue
        hero, stat = heroes[oid], stats[oid]
        team.append({
            "heroGameId": hero["id"],
            "evolution": hero.get("evo"),
            "exclusiveEquipLevel": hero.get("exclusive_equip_level"),
            "combat": hero.get("combat"),
            "buffs": hero.get("buffs", []),
            "skills": hero.get("skill", {}),
            "maxHp": stat["curMaxHp"],
            "damageDealt": stat["atk"],
            "damageDealtDisplayed": stat["atk"] // SCALE,
            "damageShare": round(stat["atk"] / total, 4) if total else 0,
            "damageTaken": stat["defense"],
            "healed": stat["cure"],
            "diedAtEnd": stat["hp"] == 0,
        })
    return {
        "timestamp": timestamp,
        "result": params.get("result"),
        "activeId": common.get("param"),
        "day": common.get("sub_param"),
        "mode": params.get("mode"),
        "durationSeconds": rnd.get("battle_cost_time"),
        "frames": rnd.get("frame"),
        "boss": {
            "heroGameId": boss["id"],
            "level": boss.get("lv"),
            "evolution": boss.get("evo"),
            "combat": boss.get("combat"),
            "maxHp": boss_stats["curMaxHp"],
            "hp": boss_stats["hp"],
            "skills": boss.get("skill", {}),
            "buffs": boss.get("buffs", []),
        },
        "totalDamage": total,
        "totalDamageDisplayed": total // SCALE,
        "team": team,
    }


def save_fights(raw: bytes, out: Path) -> tuple[int, int]:
    """Write every new fight found in the log; returns (written, already saved)."""
    written, skipped, seen = 0, 0, set()
    for timestamp, params in settlement_entries(raw):
        if timestamp in seen:  # the same window is logged twice (execFromLua and the UI log)
            continue
        seen.add(timestamp)
        moment = datetime.fromisoformat(timestamp.replace("Z", "+00:00")).astimezone(timezone.utc)
        folder = out / f"session_teamboss_{moment:%Y%m%d}" / f"fight_{moment:%H%M%S}"
        if (folder / "summary.json").exists():
            skipped += 1
            continue
        folder.mkdir(parents=True, exist_ok=True)
        clean = anonymize(params)
        (folder / "battle_data.json").write_text(json.dumps(clean, indent=1), encoding="utf-8")
        summary = summarize(timestamp, clean)
        (folder / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
        written += 1
        print(f"{folder}: boss {summary['boss']['heroGameId']}, day {summary['day']}, "
              f"damage {summary['totalDamage']:,}, {summary['durationSeconds']:.1f}s, result {summary['result']}", flush=True)
    return written, skipped


def read_log(pkg: str) -> bytes:
    with tempfile.TemporaryDirectory() as tmp:
        target = Path(tmp) / "breadcrumbs.json"
        pull_breadcrumbs(pkg, target)
        return target.read_bytes()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--file", type=Path, help="use a local breadcrumbs.json instead of pulling from the emulator")
    ap.add_argument("--out", type=Path, default=REPO / "fights")
    ap.add_argument("--pkg", default=DEFAULT_PKG)
    ap.add_argument("--resummarize", action="store_true", help="rebuild summary.json of all saved fights from their battle_data.json")
    ap.add_argument("--watch", action="store_true", help="poll the emulator until Ctrl-C and save fights as they appear")
    ap.add_argument("--interval", type=float, default=3.0, help="seconds between polls in --watch mode")
    args = ap.parse_args()

    if args.resummarize:
        for data_file in sorted(args.out.glob("session_teamboss_*/fight_*/battle_data.json")):
            params = json.loads(data_file.read_text(encoding="utf-8"))
            old = data_file.with_name("summary.json")
            timestamp = json.loads(old.read_text(encoding="utf-8"))["timestamp"] if old.exists() else ""
            old.write_text(json.dumps(summarize(timestamp, params), indent=1), encoding="utf-8")
            print(f"rebuilt {old}")
        return

    if args.watch:
        if args.file:
            sys.exit("--watch reads from the emulator, not from --file")
        print(f"watching the emulator every {args.interval:g}s, start your Team Boss fight (Ctrl-C to stop)", flush=True)
        total = 0
        try:
            while True:
                total += save_fights(read_log(args.pkg), args.out)[0]
                time.sleep(args.interval)
        except KeyboardInterrupt:
            print(f"stopped, {total} new fight(s) saved")
        return

    raw = args.file.read_bytes() if args.file else read_log(args.pkg)
    written, skipped = save_fights(raw, args.out)
    if not written and not skipped:
        print("no Team Boss fight found in the log (it only keeps the last 100 entries; use --watch before the fight)")
    else:
        print(f"{written} new fight(s), {skipped} already saved")


if __name__ == "__main__":
    main()
