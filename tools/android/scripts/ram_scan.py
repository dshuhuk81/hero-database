#!/usr/bin/env python3
"""Read-only RAM scan of a running Motto Immortal client in the emulator.

Needs a rootable emulator (Google APIs image, `adb root` works). On a Play Store image
(release-keys) the script stops with a message and touches nothing.

Safety: only reads /proc/<pid>/maps and /proc/<pid>/mem (via dd). It never writes to the
process, never attaches a debugger, never injects code and never stops the game.

What it looks for (strings are searched as ASCII and UTF-16LE):
  * hero release data:  "enable_time" values, with the enclosing JSON object if it parses
  * hero art names:     A_UI_Portrait_<Hero>_Img, A_UI_Hero_<Hero>_SkillNN
  * PNG files in RAM:   carved when the size is 838x2048 (portrait) or 144x144 (skill icon)

Usage:
  python3 -I scripts/ram_scan.py --which cn|global|both [--out out/ram_scan] [--max-region-mb 64]
  python3 -I scripts/ram_scan.py --which cn --dry-run      # only list the regions, read nothing

Output: OUT/<label>_<timestamp>/  names.json  enable_times.json  pngs/  contexts/  summary.md
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

ADB = str(Path.home() / "Library/Android/sdk/platform-tools/adb")
PACKAGES = {
    "cn": "com.tencent.tmgp.seayoo.zero",
    "global": "com.goatgames.mot.gb.gp",
}
PAGE = 4096
CHUNK = 8 * 1024 * 1024
OVERLAP = 64 * 1024
WANTED_PNG = {(838, 2048): "portrait", (144, 144): "skill"}
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
PNG_END = b"IEND\xaeB`\x82"

NAME_RE = re.compile(rb"A_UI_(?:Portrait_[A-Za-z0-9]+_Img|Hero_[A-Za-z0-9]+_Skill\d+)")
TIME_RE = re.compile(rb'"?enable_time"?\s*[:=]\s*"?(\d{4}-\d\d-\d\d[ T]\d\d:\d\d:\d\d)')
MAPS_RE = re.compile(r"^([0-9a-f]+)-([0-9a-f]+) (\S{4}) \S+ \S+ \S+\s*(.*)$")


def adb_bytes(*args: str) -> bytes:
    return subprocess.run([ADB, *args], capture_output=True).stdout


def adb_text(*args: str) -> str:
    r = subprocess.run([ADB, *args], capture_output=True, text=True)
    return (r.stdout + r.stderr).strip()


def require_root() -> None:
    adb_text("root")
    time.sleep(1.5)
    if adb_text("shell", "id -u") != "0":
        sys.exit(
            "No root in this emulator (production / Play Store image).\n"
            "Create an AVD from a 'Google APIs' (not 'Google Play') arm64 system image,\n"
            "then `adb root` works. Nothing was read or changed."
        )


def regions(pid: str, max_bytes: int) -> list[tuple[int, int, str]]:
    """Readable+writable, non-file-backed (heap, anon, il2cpp/mono allocations) regions."""
    out = []
    for line in adb_text("shell", f"cat /proc/{pid}/maps").splitlines():
        m = MAPS_RE.match(line)
        if not m:
            continue
        start, end, perms, path = int(m[1], 16), int(m[2], 16), m[3], m[4].strip()
        if perms[:2] != "rw":
            continue
        if path.startswith("/") or path in ("[vvar]", "[vsyscall]", "[vectors]"):
            continue
        if end - start > max_bytes:
            continue
        out.append((start, end, path or "[anon]"))
    return out


def read_region(pid: str, start: int, length: int) -> bytes:
    cmd = f"dd if=/proc/{pid}/mem bs={PAGE} skip={start // PAGE} count={length // PAGE} 2>/dev/null"
    return adb_bytes("exec-out", cmd)


def utf16(b: bytes) -> bytes:
    return b"".join(bytes([c, 0]) for c in b)


def enclosing_json(buf: bytes, pos: int):
    """Smallest {...} around pos that parses as JSON, searching up to 4 KiB each way."""
    lo = max(0, pos - 4096)
    open_at = pos
    while True:
        open_at = buf.rfind(b"{", lo, open_at)
        if open_at < 0:
            return None
        depth, end = 0, None
        for i in range(open_at, min(len(buf), pos + 4096)):
            c = buf[i]
            if c == 0x7B:
                depth += 1
            elif c == 0x7D:
                depth -= 1
                if depth == 0:
                    end = i + 1
                    break
        if end and end > pos:
            try:
                return json.loads(buf[open_at:end].decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                pass
        if open_at <= lo:
            return None


class Findings:
    def __init__(self, run_dir: Path):
        self.dir = run_dir
        self.names: Counter[str] = Counter()
        self.times: dict[str, dict] = {}
        self.pngs: dict[str, str] = {}
        self.seen_ctx: set[str] = set()
        (run_dir / "pngs").mkdir(parents=True, exist_ok=True)
        (run_dir / "contexts").mkdir(exist_ok=True)

    def scan(self, buf: bytes, region_start: int) -> None:
        for wide in (False, True):
            hay = buf
            if wide:
                # cheap UTF-16LE pass: strip NUL bytes only where the pattern could match
                hay = buf.replace(b"\x00", b"") if b"A\x00_\x00U\x00I\x00" in buf or b"e\x00n\x00a\x00b\x00l\x00e\x00" in buf else b""
            for m in NAME_RE.finditer(hay):
                self.names[m.group().decode()] += 1
            for m in TIME_RE.finditer(hay):
                self._time_hit(hay, m, region_start, wide)
        self._pngs(buf)

    def _time_hit(self, buf: bytes, m: re.Match, region_start: int, wide: bool) -> None:
        when = m.group(1).decode().replace("T", " ")
        obj = enclosing_json(buf, m.start()) if not wide else None
        key = None
        if isinstance(obj, dict):
            for k in ("id", "hero_id", "game_hero_id", "ID"):
                if k in obj:
                    key = f"{k}={obj[k]}"
                    break
        if key is None:
            ctx = buf[max(0, m.start() - 300): m.end() + 100]
            h = hashlib.sha1(ctx).hexdigest()[:12]
            if h in self.seen_ctx:
                return
            self.seen_ctx.add(h)
            (self.dir / "contexts" / f"{h}.bin").write_bytes(ctx)
            key = f"ctx:{h}"
        self.times.setdefault(key, {"enable_time": when, "object": obj if isinstance(obj, dict) else None})

    def _pngs(self, buf: bytes) -> None:
        pos = 0
        while (pos := buf.find(PNG_MAGIC, pos)) >= 0:
            try:
                w, h = struct.unpack(">II", buf[pos + 16: pos + 24])
            except struct.error:
                break
            kind = WANTED_PNG.get((w, h))
            if kind:
                end = buf.find(PNG_END, pos)
                if end > 0:
                    data = buf[pos: end + len(PNG_END)]
                    digest = hashlib.sha1(data).hexdigest()[:16]
                    if digest not in self.pngs:
                        name = f"{kind}_{w}x{h}_{digest}.png"
                        (self.dir / "pngs" / name).write_bytes(data)
                        self.pngs[digest] = name
            pos += 8

    def write(self, label: str, pkg: str, region_count: int, mb: float) -> None:
        names = dict(sorted(self.names.items()))
        (self.dir / "names.json").write_text(json.dumps(names, indent=2))
        (self.dir / "enable_times.json").write_text(json.dumps(dict(sorted(self.times.items())), indent=2, ensure_ascii=False))
        heroes = sorted({n.split("_")[3] for n in names if n.startswith("A_UI_Portrait_")})
        lines = [
            f"# RAM scan {label} ({pkg})",
            f"- regions scanned: {region_count}, data read: {mb:.0f} MB",
            f"- portrait names found: {len(heroes)}: {', '.join(heroes) or '-'}",
            f"- skill icon names found: {sum(1 for n in names if '_Skill' in n)}",
            f"- enable_time hits: {len(self.times)}",
            f"- PNGs carved (838x2048 / 144x144): {len(self.pngs)}",
            "",
            "Compare heroes/dates against RELEASE_SCHEDULE.md. contexts/*.bin hold raw bytes around",
            "enable_time hits whose JSON object could not be parsed.",
        ]
        (self.dir / "summary.md").write_text("\n".join(lines) + "\n")
        print("\n".join(lines))


def run(label: str, args: argparse.Namespace) -> None:
    pkg = PACKAGES[label]
    pid = adb_text("shell", f"pidof {pkg}").split()[:1]
    if not pid:
        print(f"[{label}] {pkg} is not running - start the game first, skipping.")
        return
    pid = pid[0]
    regs = regions(pid, args.max_region_mb * 1024 * 1024)
    total = sum(e - s for s, e, _ in regs) / 1e6
    print(f"[{label}] pid {pid}: {len(regs)} regions, {total:.0f} MB candidate memory")
    if args.dry_run:
        return
    run_dir = Path(args.out) / f"{label}_{time.strftime('%Y%m%d_%H%M%S')}"
    f = Findings(run_dir)
    read = 0
    for i, (start, end, _) in enumerate(regs, 1):
        pos = start
        tail = b""
        while pos < end:
            n = min(CHUNK, end - pos)
            data = read_region(pid, pos, n)
            read += len(data)
            if data:
                f.scan(tail + data, pos)
                tail = data[-OVERLAP:]
            pos += n
        if i % 200 == 0:
            print(f"   {i}/{len(regs)} regions, {len(f.names)} names, {len(f.times)} enable_time, {len(f.pngs)} PNG")
    f.write(label, pkg, len(regs), read / 1e6)
    print(f"[{label}] results in {run_dir}")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--which", choices=["cn", "global", "both"], required=True)
    ap.add_argument("--out", default="out/ram_scan")
    ap.add_argument("--max-region-mb", type=int, default=64)
    ap.add_argument("--dry-run", action="store_true", help="list regions only, read no memory")
    args = ap.parse_args()
    require_root()
    for label in (["cn", "global"] if args.which == "both" else [args.which]):
        run(label, args)


if __name__ == "__main__":
    main()
