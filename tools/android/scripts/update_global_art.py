#!/usr/bin/env python3
"""Check the global Motto Immortal client for a new resource version and pull new hero art.

Asks {entryUrl}/patch_info exactly like the game's patcher does, downloads the patch that
starts at the last version we applied (SHA-256 verified), and runs extract_hero_art.py on it.
The last applied version is kept in state/global_version.txt (seed: the 1.3.22 .apks = 100908).

Usage:
  python3 -I scripts/update_global_art.py            # check, download, extract
  python3 -I scripts/update_global_art.py --check    # only report whether an update exists
"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import os
import sys
import urllib.request
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
# Data directory (client dumps, downloads, state); the scripts themselves live in hero-database/tools/android.
ROOT = Path(os.environ.get("ANDROID_DATA_DIR", Path.cwd())).resolve()
ENTRY_URL = "https://entry-api.mot-gb.gtbackoverseas.com"
BRANCH_VERSION = 80465  # assets/branch-version.json of the global client
STATE = ROOT / "state" / "global_version.txt"
SEED_VERSION = 100908
DOWNLOADS = ROOT / "download" / "global_patch"
OUT = ROOT / "out" / "art_global"


def fetch_patch_info() -> dict:
    req = urllib.request.Request(
        ENTRY_URL + "/patch_info",
        data=json.dumps({"version": BRANCH_VERSION, "os": "android"}).encode(),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:
        body = json.load(resp)
    if body.get("status") != 0:
        raise SystemExit(f"server error: {body.get('status')}")
    return body["data"]


def pick_patch(patches: list[dict], applied: int) -> dict | None:
    """Patch 'version' is the version it starts from; take the newest one not above ours."""
    usable = [p for p in patches if p["version"] <= applied]
    return max(usable, key=lambda p: p["version"]) if usable else None


def download(patch: dict) -> Path:
    DOWNLOADS.mkdir(parents=True, exist_ok=True)
    target = DOWNLOADS / patch["path"].rsplit("/", 1)[-1]
    sha = hashlib.sha256()
    with urllib.request.urlopen(patch["path"], timeout=60) as resp, open(target, "wb") as out:
        while chunk := resp.read(1 << 20):
            out.write(chunk)
            sha.update(chunk)
    if sha.hexdigest() != patch["sha256"]:
        target.unlink()
        raise SystemExit(f"SHA-256 mismatch for {patch['path']}")
    return target


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="only report, download nothing")
    args = ap.parse_args()

    applied = int(STATE.read_text().strip()) if STATE.exists() else SEED_VERSION
    info = fetch_patch_info()
    current = info["currentVersion"]
    print(f"applied={applied} server={current} build={info.get('buildNumber')} branch={info.get('branch')}")
    if current <= applied:
        print("Up to date.")
        return 0
    if info.get("newAppDownloadUrl") and info.get("oldestVersion", 0) > applied:
        print("Client too old for hot-update: a new APK/AAB is required.")
        return 2

    patch = pick_patch(info["channels"]["common"]["patches"], applied)
    if patch is None:
        print("No patch starts at or below the applied version; a full APK is needed.")
        return 2
    print(f"Update available: patch {patch['version']}->{current}, {patch['size'] / 1e6:.1f} MB")
    if args.check:
        return 0

    path = download(patch)
    print(f"downloaded {path}")
    subprocess.run([sys.executable, "-I", str(SCRIPTS / "extract_hero_art.py"), str(path), "--out", str(OUT)], check=True)
    STATE.parent.mkdir(exist_ok=True)
    STATE.write_text(str(current))
    print(f"state -> {current}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
