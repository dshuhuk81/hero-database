#!/usr/bin/env python3
"""Write out/site_data/hero_releases.json (data contract phase 1, see hero-database
docs/superpowers/specs/2026-10-28-phase1-data-contract-design.md).

Sources: hero_detail.json (enable_time) + hero_skin.json (portrait_normal) of the Global and CN
configs, EN names from out/hero_name_map.json (RAM scan of the Global language pack), fallback
scripts/data/hero_names.json (gameId -> name). Placeholders (year 2099, 2027-12-12 alt slots) -> null.
Alt/skin slots (5+ digit ids) are not exported; heroes without a Global entry get globalRelease null.

CN is optional: without --cn/--client-cn the cnRelease values and the CN client version are carried
over from the existing hero_releases.json in --out (null if there is none).

Usage: python3 -I scripts/export_hero_releases.py --global X_GLOBAL [--cn X_CN] \\
         --client-global v102687 [--client-cn 1.0.13] [--out out/site_data]
"""
import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

PLACEHOLDER = re.compile(r"^(2099-|2027-12-12)")


def load(path):
    return {k: v for k, v in json.loads(Path(path).read_text()).items() if isinstance(v, dict)}


def date_or_none(entry):
    et = (entry or {}).get("enable_time") or ""
    return None if not et or PLACEHOLDER.match(et) else et[:10]


def base_skins(skins):
    out = {}
    for s in skins.values():
        h = s.get("hero")
        if h and (h not in out or s["id"] < out[h]["id"]):
            out[h] = s
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--global", dest="glob", type=Path, required=True)
    ap.add_argument("--cn", type=Path, default=None)
    ap.add_argument("--hero-names", type=Path, default=Path(__file__).parent / "data/hero_names.json",
                    help="gameId -> EN name for heroes missing in hero_name_map.json")
    ap.add_argument("--names", type=Path, default=Path("out/hero_name_map.json"))
    ap.add_argument("--client-global", required=True)
    ap.add_argument("--client-cn", default=None)
    ap.add_argument("--out", type=Path, default=Path("out/site_data"))
    a = ap.parse_args()

    G = load(a.glob / "client/config/hero_detail.json")
    prev = {}
    prev_file = a.out / "hero_releases.json"
    if a.cn is None and prev_file.exists():
        prev = json.loads(prev_file.read_text())
    prev_h = {str(h["gameId"]): h for h in prev.get("heroes", [])}
    prev_cn = {k: h.get("cnRelease") for k, h in prev_h.items()}
    C = load(a.cn / "client/config/hero_detail.json") if a.cn else {}
    skin = base_skins(load(a.glob / "client/config/hero_skin.json"))
    skin_cn = base_skins(load(a.cn / "client/config/hero_skin.json")) if a.cn else {}
    en = {str(r["id"]): r for r in json.loads(a.names.read_text())} if a.names.exists() else {}
    site_names = json.loads(a.hero_names.read_text()) if a.hero_names.exists() else {}

    heroes, notes = [], {"no_global_entry": [], "placeholder_2099_or_altslot": [], "no_enable_time_launch_heroes": [], "no_name": []}
    for gid in sorted({int(k) for k in list(G) + list(C) + list(prev_cn) if 1000 <= int(k) <= 5999}):
        k = str(gid)
        g, c = G.get(k), C.get(k)
        sk = skin.get(gid) or skin_cn.get(gid) or {}
        portrait = sk.get("portrait_normal") or None
        internal = re.sub(r"^A_UI_Portrait_|_Img$", "", sk["portrait"]) if sk.get("portrait") else None
        if a.cn is None:
            portrait = portrait or (prev_h.get(k) or {}).get("portrait")
            internal = internal or (prev_h.get(k) or {}).get("internalName")
        name = (en.get(k) or {}).get("en") or site_names.get(k)
        gr = date_or_none(g)
        heroes.append({
            "gameId": gid, "name": name, "internalName": internal,
            "globalRelease": gr, "cnRelease": date_or_none(c) if a.cn else prev_cn.get(k),
            "globalSource": "client" if gr else None, "portrait": portrait,
        })
        if g is None:
            notes["no_global_entry"].append(gid)
        elif gr is None and (g.get("enable_time") or ""):
            notes["placeholder_2099_or_altslot"].append(gid)
        elif gr is None:
            notes["no_enable_time_launch_heroes"].append(gid)
        if not name:
            notes["no_name"].append(gid)

    out = {"generatedAt": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
           "client": {"global": a.client_global, "cn": a.client_cn or (prev.get("client") or {}).get("cn")}, "heroes": heroes}
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "hero_releases.json").write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(heroes)} Helden -> {a.out / 'hero_releases.json'}")
    for label, ids in notes.items():
        print(f"  {label}: {len(ids)} {ids}")


if __name__ == "__main__":
    main()
