#!/usr/bin/env python3
"""Read-only status check of the running Android emulator and the Motto Immortal clients (CN, Global, KR).

Reports: adb device, root availability, per package installed/version/pid/memory, and the
on-disk game data folder (/sdcard/Android/data/<pkg>/files, readable without root).
With --pull it copies that folder to OUT/<label>/ (copy only, nothing is changed on the device);
the pulled packages can then go through scripts/motto_crypt.py.

Usage:
  python3 -I scripts/emu_status.py [--pull] [--out out/emu_pull]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ADB = str(Path.home() / "Library/Android/sdk/platform-tools/adb")

PACKAGES = {
    "cn": "com.tencent.tmgp.seayoo.zero",
    "global": "com.goatgames.mot.gb.gp",
    "kr": "com.hkgt.mot.kr.gp",
}


def adb(*args: str, check: bool = False) -> str:
    r = subprocess.run([ADB, *args], capture_output=True, text=True)
    if check and r.returncode:
        sys.exit(f"adb {' '.join(args)} failed: {r.stderr.strip()}")
    return (r.stdout + r.stderr).strip()


def sh(cmd: str) -> str:
    return adb("shell", cmd)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pull", action="store_true", help="copy the game data folders to --out")
    ap.add_argument("--out", default="out/emu_pull")
    args = ap.parse_args()

    devices = [l for l in adb("devices").splitlines()[1:] if l.strip().endswith("device")]
    if not devices:
        sys.exit("No emulator found (adb devices is empty).")
    print(f"device      : {devices[0].split()[0]}")
    print(f"image       : {sh('getprop ro.build.fingerprint')}")
    print(f"build tags  : {sh('getprop ro.build.tags')}  (release-keys = no root possible)")
    uid = sh("id -u")
    rootable = "su: inaccessible" not in sh("su 0 id 2>&1") or uid == "0"
    print(f"shell uid   : {uid}   root usable: {'yes' if rootable else 'NO -> RAM scan not possible'}")
    print()

    for label, pkg in PACKAGES.items():
        print(f"[{label}] {pkg}")
        if f"package:{pkg}" not in sh(f"pm list packages {pkg}"):
            print("   not installed\n")
            continue
        info = sh(f"dumpsys package {pkg}")
        ver = next((l.strip() for l in info.splitlines() if "versionName=" in l), "versionName=?")
        print(f"   {ver}")
        pid = sh(f"pidof {pkg}")
        print(f"   pid: {pid or 'not running'}")
        if pid:
            mem = [l.strip() for l in sh(f"dumpsys meminfo {pkg}").splitlines() if "TOTAL" in l][:1]
            print(f"   {mem[0] if mem else 'meminfo n/a'}")
        files = f"/sdcard/Android/data/{pkg}/files"
        print(f"   data folder: {files}")
        print("   " + sh(f"du -sh {files} 2>&1 | tail -1"))
        for line in sh(f"ls {files} 2>&1").splitlines()[:15]:
            print(f"     {line}")
        if args.pull:
            dest = Path(args.out) / label
            dest.mkdir(parents=True, exist_ok=True)
            print(f"   pulling -> {dest}")
            print("   " + adb("pull", files, str(dest)).splitlines()[-1])
        print()


if __name__ == "__main__":
    main()
