#!/usr/bin/env python3
"""Extract every 2D UI graphic (Texture2D of texture bundles, Sprites of atlas bundles) from a Motto Immortal client.

Inputs are the same as extract_hero_art.py: .apk/.apks/.xapk or a folder of loose bundles (adb-pulled data/packages).
Placeholder files (about 1 KB, not yet downloaded by the game) are ignored.

  python3 -I scripts/extract_all_art.py INPUT [INPUT ...] --out OUT_DIR [--overwrite]

Layout: OUT_DIR/<group>/<bundle>/<AssetName>.png, group = the bundle prefix after new_texture_/new_atlas_
(e.g. ui_totem, ui_item, ui_herofigure, scene_cave). OUT_DIR/index.tsv lists group, bundle, asset, size, file.
"""
from __future__ import annotations

import argparse
import re
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from extract_hero_art import iter_zips, load_bundle  # noqa: E402

TEX = re.compile(r"^(?:new_)?texture_(.+?)(?:[._]assetbundle)?$", re.I)
ATLAS = re.compile(r"^(?:new_)?atlas_sa_(.+?)(?:[._]assetbundle)?$", re.I)
SAFE = re.compile(r"[^\w.\-]+")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--overwrite", action="store_true")
    args = ap.parse_args()
    warnings.simplefilter("ignore")
    rows, saved, failed = [], 0, []
    for src in args.inputs:
        for zf in iter_zips(src):
            for name in sorted(zf.namelist()):
                base = name.rsplit("/", 1)[-1]
                m_tex, m_atlas = TEX.match(base) or TEX.match(base.removeprefix("new_")), ATLAS.match(base) or ATLAS.match(base.removeprefix("new_"))
                if not (m_tex or m_atlas) or base.endswith((".png", ".zip", ".json")):
                    continue
                try:
                    raw = zf.read(name)
                    if len(raw) < 2048:
                        continue
                    env = load_bundle(raw)
                except Exception as exc:  # noqa: BLE001
                    failed.append(f"{base}: {exc}")
                    continue
                key = (m_atlas or m_tex).group(1)
                group = key.split("_")[0] + "_" + key.split("_")[1] if "_" in key else key
                kind = "Sprite" if m_atlas else "Texture2D"
                for obj in env.objects:
                    if obj.type.name != kind:
                        continue
                    try:
                        d = obj.read()
                        img = d.image
                        target = args.out / SAFE.sub("_", group) / SAFE.sub("_", key) / f"{SAFE.sub('_', d.m_Name)}.png"
                        if not target.exists() or args.overwrite:
                            target.parent.mkdir(parents=True, exist_ok=True)
                            img.save(target)
                            saved += 1
                        rows.append((group, key, d.m_Name, f"{img.width}x{img.height}", str(target.relative_to(args.out))))
                    except Exception as exc:  # noqa: BLE001
                        failed.append(f"{base}/{obj.path_id}: {exc}")
        print(f"{src}: {saved} new files so far, {len(rows)} assets indexed")
    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / "index.tsv", "w") as fh:
        fh.write("group\tbundle\tasset\tsize\tfile\n")
        fh.writelines("\t".join(r) + "\n" for r in sorted(rows))
    if failed:
        (args.out / "failed.txt").write_text("\n".join(failed))
        print(f"{len(failed)} failures, see failed.txt")
    return 0


if __name__ == "__main__":
    sys.exit(main())
