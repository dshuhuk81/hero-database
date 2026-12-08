#!/usr/bin/env python3
"""Read the friends' mercenary (borrowable) heroes from the RAM of the Global client.

For every borrowable hero the client holds, per friend: owner, combat power, evo, level, the four
artifacts with their awakened effects, and the virtue grid (collection items). The data is only in
memory while the hero's "Mercenary" popup has been opened, so each hero must be tapped once.

Needs the rootable emulator (Google APIs image, `adb root` works) with the Global client running and
the Mercenary screen open (lobby -> Friends -> Mercenary, "Deity List" at the bottom).
Read-only: only reads /proc/<pid>/maps and /proc/<pid>/mem; the only input it sends are taps/closes
that you ask for with the `tap` command. It never presses "Request".

Commands (run from the data dir via tools/android/run.sh):
  scan                 harvest everything that is in RAM right now (also the full hero list)
  tap X,Y [X,Y ...]    for each cell: tap it, wait, scan, close the popup (see CELL GRID below)
  coverage             compare harvested heroes with the hero list; print the missing hero ids
  build                resolve names from the client config and write mercenaries_all.json / .md
  clear                delete the harvest store

CELL GRID (Pixel 8 class screen 1080x2424, Deity List open, scrolled to the top):
  columns x = 148 343 540 735 930; rows y = 1465 1738 1990 (the third row sits under the filter bar)
  After scrolling the list (adb input swipe 540 1450 540 1950 1800 moves about two rows) take a
  screenshot and read the row positions from it. The red cards (ids 101-403) sit at the very end.
  Taps are plain coordinates; the popup close button is at CLOSE_XY.
  Tip: `scan` after any tap also catches earlier heroes still in memory, so `coverage` is the only
  reliable check which heroes are done.

Output (OUT = $ANDROID_DATA_DIR/out/mercenaries):
  harvest.json, borrow_list.json, mercenaries_all.json, mercenaries_all.md
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
import subprocess
import sys
import time
import zlib
from pathlib import Path

ADB = str(Path.home() / "Library/Android/sdk/platform-tools/adb")
PKG = "com.goatgames.mot.gb.gp"
DATA_DIR = Path(os.environ.get("ANDROID_DATA_DIR", Path.home() / "Downloads/Sites/android"))
OUT = DATA_DIR / "out" / "mercenaries"
CLOSE_XY = (980, 668)
MAX_REGION = 256 * 2**20
DEV_SCRIPT = "/data/local/tmp/merc_scan_cmds.sh"

ENTRY_START = r'{"talent_ids":\[[0-9,]*\],"user":{"uid"'
BORROW_RX = re.compile(
    rb'\{"friends":\[(?:\{"uid":"\d+","hero_oid":"[^"]+"\},?)+\],"talent_ids":\[[^\]]*\],'
    rb'"hero_id":\d+,"hero_evo":\d+,"applied":(?:true|false),"borrowed":(?:true|false)\}'
)
MAPS_RE = re.compile(r"^([0-9a-f]+)-([0-9a-f]+) (\S{4}) \S+ \S+ \S+\s*(.*)$")


def adb(*args: str) -> str:
    return subprocess.run([ADB, *args], capture_output=True, text=True).stdout


def adb_bytes(*args: str) -> bytes:
    return subprocess.run([ADB, *args], capture_output=True).stdout


def require_root() -> str:
    adb("root")
    time.sleep(1.5)
    if adb("shell", "id -u").strip() != "0":
        sys.exit("No root in this emulator (adb root refused). Use the Google APIs (non-Play) AVD.")
    pid = adb("shell", f"pidof {PKG}").strip().split()
    if not pid:
        sys.exit(f"{PKG} is not running. Start the Global client and open the Mercenary screen.")
    return pid[0]


def regions(pid: str) -> list[tuple[int, int]]:
    out = []
    for line in adb("shell", f"cat /proc/{pid}/maps").splitlines():
        m = MAPS_RE.match(line)
        if not m or m[3][:2] != "rw" or m[4].startswith("/"):
            continue
        s, e = int(m[1], 16), int(m[2], 16)
        if e - s <= MAX_REGION:
            out.append((s, e))
    return out


def device_hits(pid: str) -> list[tuple[int, int]]:
    """Find entry starts on the device (grep inside the shell, no 2 GB transfer).

    The device shell has 32-bit arithmetic, so the dd skip/count values are computed here.
    """
    lines = ["#!/system/bin/sh"]
    for s, e in regions(pid):
        lines.append(
            f"dd if=/proc/{pid}/mem bs=4096 skip={s // 4096} count={(e - s) // 4096} 2>/dev/null"
            f" | grep -a -b -o '{ENTRY_START}' | sed 's/^/{s} /'"
        )
    local = OUT / "scan_cmds.sh"
    local.write_text("\n".join(lines) + "\n")
    adb("push", str(local), DEV_SCRIPT)
    hits = []
    for line in adb("shell", f"sh {DEV_SCRIPT}").splitlines():
        m = re.match(r"\s*(\d+) (\d+):", line)
        if m:
            hits.append((int(m[1]), int(m[2])))
    return hits


def load(name: str, default):
    p = OUT / name
    return json.loads(p.read_text()) if p.exists() else default


def save(name: str, obj) -> None:
    (OUT / name).write_text(json.dumps(obj, ensure_ascii=False))


def scan(pid: str) -> int:
    """Harvest friend/hero entries and the hero list from RAM. Returns the number of new entries."""
    store = load("harvest.json", {})
    dec = json.JSONDecoder()
    new = 0
    for base, off in device_hits(pid):
        addr = base + off
        page = addr // 4096 * 4096
        data = adb_bytes("exec-out", f"dd if=/proc/{pid}/mem bs=4096 skip={page // 4096} count=40 2>/dev/null")
        text = data[addr - page:].split(b"\x00", 1)[0].decode("utf8", "replace")
        try:
            obj, _ = dec.raw_decode(text)
            key = obj["user"]["uid"] + "|" + obj["hero"]["oid"]
        except Exception:
            continue
        old = store.get(key)
        if old is None:
            new += 1
        if old is None or len(json.dumps(obj)) > len(json.dumps(old)):
            store[key] = obj
    save("harvest.json", store)
    return new


def scan_hero_list(pid: str) -> int:
    """The per-hero list (hero id, evo, which friends own it). Needs a host-side RAM read."""
    found = {x["hero_id"]: x for x in load("borrow_list.json", [])}
    for s, e in regions(pid):
        buf = adb_bytes("exec-out", f"dd if=/proc/{pid}/mem bs=4096 skip={s // 4096} count={(e - s) // 4096} 2>/dev/null")
        for m in BORROW_RX.finditer(buf):
            try:
                d = json.loads(m.group(0))
            except ValueError:
                continue
            found[d["hero_id"]] = d
    save("borrow_list.json", list(found.values()))
    return len(found)


def cmd_scan(args) -> None:
    pid = require_root()
    n = scan(pid)
    print(f"new entries: {n}, total: {len(load('harvest.json', {}))}")
    if args.hero_list:
        print(f"hero list: {scan_hero_list(pid)} heroes (host read, takes a few minutes)")


def cmd_tap(args) -> None:
    pid = require_root()
    for cell in args.cells:
        x, y = (int(v) for v in cell.split(","))
        adb("shell", f"input tap {x} {y}")
        time.sleep(args.wait)
        n = scan(pid)
        print(f"{cell}: {n} new entries", flush=True)
        adb("shell", f"input tap {CLOSE_XY[0]} {CLOSE_XY[1]}")
        time.sleep(1.2)
    print("total entries:", len(load("harvest.json", {})))


def missing_ids() -> tuple[set[int], set[int]]:
    wanted = {e["hero_id"] for e in load("borrow_list.json", [])}
    have = {v["hero"]["id"] for v in load("harvest.json", {}).values()}
    return wanted, have


def cmd_coverage(_args) -> None:
    wanted, have = missing_ids()
    if not wanted:
        sys.exit("No hero list yet: run `scan --hero-list` while the Mercenary screen is open.")
    print(f"heroes in list: {len(wanted)}, harvested: {len(have & wanted)}")
    print("missing:", sorted(wanted - have) or "none")


def find_config_dir() -> Path:
    cands = sorted(DATA_DIR.glob("out/emu_pull/*/x_global/client/config"), reverse=True)
    if not cands:
        sys.exit("No unpacked Global config found under out/emu_pull/*/x_global (run unpack_config.py).")
    return cands[0].parent.parent


def cmd_build(args) -> None:
    base = Path(args.config_dir) if args.config_dir else find_config_dir()
    tx: dict[str, str] = {}
    for f in (base / "EN_US").iterdir():
        try:
            for k, v in json.loads(zlib.decompress(f.read_bytes(), -15)):
                tx[k] = v
        except Exception:
            pass
    cfg = lambda p: json.loads((base / "client/config" / p).read_text())
    enum, col = cfg("hero_enumeration.json"), cfg("collection/collection.json")
    eq, hd = cfg("equip/equip_detail.json"), cfg("hero_detail.json")
    T = lambda k: tx.get(k, k)
    borrow = {e["hero_id"]: e for e in load("borrow_list.json", [])}
    heroes = collections.defaultdict(list)
    for o in load("harvest.json", {}).values():
        h = o["hero"]
        arts = [
            {
                "slot": int(slot), "id": q["id"], "name": T(eq.get(str(q["id"]), {}).get("name", "")),
                "effects": [
                    {"id": a["attr_id"], "name": T(enum.get(str(a["attr_id"]), {}).get("name", "?")), "level": a["level"]}
                    for a in q["awake"]["attrs"]
                ],
            }
            for slot, q in sorted(h.get("equips", {}).items())
        ]
        g = h.get("collection_grid")
        virt = None
        if g:
            items = [
                {"id": p["collection"]["id"], "name": T(col.get(str(p["collection"]["id"]), {}).get("name", "?")),
                 "level": p["collection"]["level"], "star": p["collection"]["star"]}
                for p in g["placements"].values()
            ]
            virt = {"grid_id": g.get("grid_id"), "skills": g.get("skills"), "items": sorted(items, key=lambda i: i["id"])}
        heroes[h["id"]].append({
            "owner": o["user"]["name"], "uid": o["user"]["uid"], "combat": int(h["combat"]),
            "evo": h["evo"], "lv": h["lv"], "artifacts": arts, "virtues": virt,
        })
    result, md = [], ["# Mercenary list (RAM export, Global client)\n"]
    for hid in sorted(heroes):
        owners = sorted(heroes[hid], key=lambda r: -r["combat"])
        name = T(hd.get(str(hid), {}).get("name", "?"))
        listed = len(borrow.get(hid, {}).get("friends", []))
        result.append({"hero_id": hid, "hero": name, "friends_in_list": listed, "captured": len(owners), "owners": owners})
        md.append(f"# {name} (ID {hid}) - {len(owners)} of {listed} friends captured")
        for o in owners:
            md.append(f"## {o['owner']} - {o['combat']:,} - Evo {o['evo']} - Lv {o['lv']}")
            for a in o["artifacts"]:
                md.append(f"- {a['name']}: " + ", ".join(f"{e['name']} L{e['level']}" for e in a["effects"]))
            v = o["virtues"]
            md.append("- Virtues: " + (", ".join(f"{i['name']} Lv{i['level']}/{i['star']}*" for i in v["items"]) if v else "-"))
        md.append("")
    (OUT / "mercenaries_all.json").write_text(json.dumps(result, ensure_ascii=False, indent=1))
    (OUT / "mercenaries_all.md").write_text("\n".join(md))
    print(f"{len(result)} heroes, {sum(r['captured'] for r in result)} entries -> {OUT}")


def cmd_clear(_args) -> None:
    for n in ("harvest.json", "borrow_list.json"):
        (OUT / n).unlink(missing_ok=True)
    print("cleared")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("scan")
    p.add_argument("--hero-list", action="store_true", help="also read the full hero list (slow host read)")
    p.set_defaults(fn=cmd_scan)
    p = sub.add_parser("tap")
    p.add_argument("cells", nargs="+", help="X,Y screen coordinates")
    p.add_argument("--wait", type=float, default=3.2, help="seconds to wait for the popup data")
    p.set_defaults(fn=cmd_tap)
    sub.add_parser("coverage").set_defaults(fn=cmd_coverage)
    p = sub.add_parser("build")
    p.add_argument("--config-dir", help="unpacked x_global dir (default: newest under out/emu_pull)")
    p.set_defaults(fn=cmd_build)
    sub.add_parser("clear").set_defaults(fn=cmd_clear)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    args.fn(args)


if __name__ == "__main__":
    main()
