#!/usr/bin/env python3
"""Build the hero-database site assets (portraits + skill icons) from the Global client art.

Reads
  - hero-database/src/data/game_id_mapping.json      project id -> game_hero_id
  - Global config hero_detail.json / hero_skin.json   release gate + portrait / skill icon names
  - OUT/art_new_global/{portraits,skills}             PNGs from extract_hero_art.py run on the emulator's data/packages.
                                                      NOT art_global: its portraits are opaque with a white background.
Writes (only with --write) to a staging dir that mirrors the R2 keys the site JSONs reference:
  heroes/{project_id}.webp                 838x2048 portrait
  skills/{project_id}_skill_{1-4}.webp     144x144 (game Skill03/01/02/04 = skill_1..4)
  skills/{project_id}_relic.webp           game Skill06 (ex_equip_skill_icon)

Hero portraits without transparency, or shared by several heroes, are reported and skipped (--allow-opaque overrides).
A hero is built only if it is in the mapping with a game_hero_id AND released in the Global
config (entry exists; no enable_time = always on, else enable_time <= today). CN-only heroes are never built. Nothing is uploaded here.

Usage:
  python3 -I scripts/build_site_assets.py --config out/emu_pull/20261028_plain/x_global \\
      --art out/art_new_global [--repo <hero-database>] [--write --out out/site_public] [--today YYYY-MM-DD]
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

import re
from PIL import Image

SKILL_KEYS = [("skill_1", "skill_icon_1"), ("skill_2", "skill_icon_2"), ("skill_3", "skill_icon_3"),
              ("skill_4", "skill_icon_4"), ("relic", "ex_equip_skill_icon")]


def load(path: Path) -> dict:
    return {k: v for k, v in json.loads(path.read_text()).items() if isinstance(v, dict)}


def has_transparency(path: Path) -> bool:
    """True when the image has any pixel with alpha < 250. Hero cutouts need this: the site puts a hall
    backdrop behind them, and opaque portraits (art_global / art_cn) come with a white background."""
    with Image.open(path) as im:
        return "A" in im.getbands() and im.getchannel("A").getextrema()[0] < 250


def split_shared_portraits(todo: list) -> tuple[list, list]:
    """Splits off hero portraits whose source file is used by more than one hero. The game's hero_skin
    points several heroes at the same portrait when they have none of their own (that is how eight
    different heroes ended up with Cancer's image), so none of them can be trusted."""
    uses: dict[Path, int] = {}
    for src, key in todo:
        if key.startswith("heroes/"):
            uses[src] = uses.get(src, 0) + 1
    shared = [(src, key) for src, key in todo if key.startswith("heroes/") and uses[src] > 1]
    return [item for item in todo if item not in shared], shared


def index(folder: Path) -> dict[str, Path]:
    return {p.stem.lower(): p for p in folder.glob("*.png")}


def index_many(folders: list[Path]) -> dict[str, Path]:
    """Merges several art folders; the first folder wins for a name, later ones fill the gaps."""
    merged: dict[str, Path] = {}
    for folder in folders:
        for name, path in index(folder).items():
            merged.setdefault(name, path)
    return merged


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--config", type=Path, required=True, help="extracted Global config root (contains client/config)")
    ap.add_argument("--art", type=Path, nargs="+", required=True, help="art folder(s) with portraits/ and skills/; earlier ones win, e.g. out/art_new_global out/art_global")
    ap.add_argument("--repo", type=Path, default=Path(__file__).resolve().parents[3], help="hero-database checkout (default: the repo these scripts live in)")
    ap.add_argument("--out", type=Path, default=Path("out/site_public"))
    ap.add_argument("--write", action="store_true", help="convert and write; default is a dry run")
    ap.add_argument("--today", default=date.today().isoformat())
    ap.add_argument("--include-unreleased", action="store_true", help="also build heroes whose Global enable_time is in the future")
    ap.add_argument("--cn-config", type=Path, help="extracted CN config root; with --art-cn adds every CN hero not yet in the mapping")
    ap.add_argument("--art-cn", type=Path, help="CN art folder (portraits/, skills/), used as fallback to --art")
    ap.add_argument("--hero-releases", type=Path, default=Path("out/site_data/hero_releases.json"))
    ap.add_argument("--allow-opaque", action="store_true", help="also write hero portraits without transparency (default: skip and report them)")
    ap.add_argument("--update-mapping", action="store_true", help="with --write: add the new heroes to game_id_mapping.json")
    args = ap.parse_args()

    cfg = args.config / "client/config"
    detail, skins = load(cfg / "hero_detail.json"), load(cfg / "hero_skin.json")
    mapping = json.loads((args.repo / "src/data/game_id_mapping.json").read_text())
    portraits, skills = index_many([a / "portraits" for a in args.art]), index_many([a / "skills" for a in args.art])

    base_skin: dict[int, dict] = {}
    for s in skins.values():
        h = s.get("hero")
        if h and (h not in base_skin or s["id"] < base_skin[h]["id"]):
            base_skin[h] = s

    cn_detail, cn_skin, cn_portraits, cn_skills = {}, {}, {}, {}
    if args.cn_config and args.art_cn:
        cn_detail = load(args.cn_config / "client/config/hero_detail.json")
        for sk in load(args.cn_config / "client/config/hero_skin.json").values():
            h = sk.get("hero")
            if h and (h not in cn_skin or sk["id"] < cn_skin[h]["id"]):
                cn_skin[h] = sk
        cn_portraits, cn_skills = index(args.art_cn / "portraits"), index(args.art_cn / "skills")

    todo, report = [], {"skipped_unreleased": [], "no_game_id": [], "portrait_missing": [], "skill_missing": []}
    for pid, entry in sorted(mapping.items()):
        if entry.get("alias_of"):
            continue
        gid = entry.get("game_hero_id")
        if not gid:
            report["no_game_id"].append(pid)
            continue
        d = detail.get(str(gid))
        et = (d or {}).get("enable_time") or ""
        if d is None and args.include_unreleased:
            d = cn_detail.get(str(gid))
        if d is None or (et and et[:10] > args.today and not args.include_unreleased):
            report["skipped_unreleased"].append(f"{pid} ({gid}: {et[:10] or 'kein Global-Eintrag'})")
            continue
        skin = base_skin.get(gid) or cn_skin.get(gid)
        if not skin:
            report["portrait_missing"].append(f"{pid} ({gid}): kein hero_skin")
            continue
        src = portraits.get((skin.get("portrait") or "").lower()) or cn_portraits.get((skin.get("portrait") or "").lower())
        if src:
            todo.append((src, f"heroes/{pid}.webp"))
        else:
            report["portrait_missing"].append(f"{pid} ({gid}): {skin.get('portrait')}")
        for key, field in SKILL_KEYS:
            name = skin.get(field)
            src = skills.get((name or "").lower()) or cn_skills.get((name or "").lower())
            if src:
                todo.append((src, f"skills/{pid}_{key}.webp"))
            elif name:
                report["skill_missing"].append(f"{pid}_{key}: {name}")

    new_heroes = {}
    if args.cn_config and args.art_cn:
        en = {h["gameId"]: h.get("name") for h in json.loads(args.hero_releases.read_text())["heroes"]} if args.hero_releases.exists() else {}
        site_ids = {}
        for f in (args.repo / "src/data/heroes").glob("*.json"):
            try:
                hj = json.loads(f.read_text())
                if isinstance(hj, dict) and hj.get("heroID"):
                    site_ids[int(hj["heroID"])] = hj.get("id") or f.stem
            except ValueError:
                pass
        covered = {e.get("game_hero_id") for e in mapping.values() if e.get("game_hero_id")}
        for gid in sorted(int(k) for k in cn_detail if 1000 <= int(k) <= 5999):
            if gid in covered:
                continue
            skin = base_skin.get(gid) or cn_skin.get(gid)
            if not skin or not skin.get("portrait"):
                report["portrait_missing"].append(f"game {gid}: kein hero_skin/portrait")
                continue
            internal = re.sub(r"^A_UI_Portrait_|_Img$", "", skin["portrait"])
            src = portraits.get(skin["portrait"].lower()) or cn_portraits.get(skin["portrait"].lower())
            if not src:
                report["portrait_missing"].append(f"game {gid} ({internal}): kein Portrait in Global- oder CN-Art")
                continue
            pid = site_ids.get(gid) or re.sub(r"[^a-z0-9]+", "-", (en.get(gid) or internal).lower()).strip("-")
            origin = "site_json" if gid in site_ids else ("en_name" if en.get(gid) else "internal_name")
            todo.append((src, f"heroes/{pid}.webp"))
            n_skills = 0
            for key, field in SKILL_KEYS:
                name = skin.get(field)
                ssrc = skills.get((name or "").lower()) or cn_skills.get((name or "").lower())
                if ssrc:
                    todo.append((ssrc, f"skills/{pid}_{key}.webp")); n_skills += 1
                elif name:
                    report["skill_missing"].append(f"{pid}_{key}: {name}")
            new_heroes[pid] = {"game_hero_id": gid, "internal_name": internal, "id_source": origin, "skills": n_skills,
                               "portrait_from": "global" if portraits.get(skin["portrait"].lower()) else "cn"}
        report["new_cn_heroes"] = [f"{k} ({v['game_hero_id']}, id aus {v['id_source']})" for k, v in new_heroes.items()]
        if args.write:
            args.out.mkdir(parents=True, exist_ok=True)
            (args.out / "new_hero_ids.json").write_text(json.dumps(new_heroes, indent=2, ensure_ascii=False) + "\n")
        if args.write and args.update_mapping:
            mp = args.repo / "src/data/game_id_mapping.json"
            raw = mp.read_text()
            for pid, v in new_heroes.items():
                mapping[pid] = {"game_hero_id": v["game_hero_id"], "all_game_hero_ids": None, "match_confidence": "high",
                                "match_method": "cn_client_hero_skin_2026-10-28", "status": "not_yet_released", "notes": "Nur im CN-Client; Grafiken aus CN-Art. Slot-Reihenfolge der Skills nach CN-Config.",
                                "assets": {"internal_name": v["internal_name"]}}
            mp.write_text(json.dumps(mapping, indent=2 if '\n  "' in raw else 4, ensure_ascii=False) + ("\n" if raw.endswith("\n") else ""))

    if not args.allow_opaque:
        todo, shared = split_shared_portraits(todo)
        report["portrait_shared"] = [f"{key[len('heroes/'):-len('.webp')]} ({src.name})" for src, key in shared]
        opaque = [(src, key) for src, key in todo if key.startswith("heroes/") and not has_transparency(src)]
        report["portrait_opaque"] = [f"{key[len('heroes/'):-len('.webp')]} ({src.parent.name}/{src.name})" for src, key in opaque]
        todo = [item for item in todo if item not in opaque]

    print(f"{'WRITE' if args.write else 'DRY RUN'}: {len(todo)} files "
          f"({sum(k.startswith('heroes/') for _, k in todo)} portraits, "
          f"{sum(k.startswith('skills/') for _, k in todo)} skill icons) -> {args.out}")
    for label, items in report.items():
        print(f"  {label}: {len(items)}" + (f"  {', '.join(items[:12])}{' ...' if len(items) > 12 else ''}" if items else ""))

    if args.write:
        for src, key in todo:
            dest = args.out / key
            dest.parent.mkdir(parents=True, exist_ok=True)
            Image.open(src).convert("RGBA").save(dest, "WEBP", quality=90)
        print(f"written to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
