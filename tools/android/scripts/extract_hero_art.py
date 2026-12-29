#!/usr/bin/env python3
"""Extract hero portraits (838x2048) and skill icons (144x144) from a Motto Immortal client.

Accepts .apk / .apks / .xapk (nested split APKs are read too) or a folder of loose bundles (adb-pulled data/packages). The game's asset bundles
carry a decoy UnityFS header: the real bundle starts at the second "UnityFS" magic and
the Unity version is blanked, so UnityPy needs an explicit fallback version.

  portraits   bundles ...herofigure_a_ui_portrait_<hero>_img -> A_UI_Portrait_<Hero>_Img.png
  skill icons sprites A_UI_Hero_<Hero>_SkillNN in the skill atlases -> A_UI_Hero_<Hero>_SkillNN.png

Usage:
  python3 -I scripts/extract_hero_art.py GAME.apk [GAME.apks ...] --out OUT_DIR
Writes OUT_DIR/portraits and OUT_DIR/skills; existing files are kept unless --overwrite.
Portraits without transparency are skipped and listed (see save_portrait); the emulator's data/packages
(new_texture_ui_herofigure_*) give 838x2048 cutouts, APK and CDN-patch bundles give opaque 1024x2048 ones.
"""
from __future__ import annotations

import argparse
import io
import re
import sys
import warnings
import zipfile
from pathlib import Path

import UnityPy

UnityPy.config.FALLBACK_UNITY_VERSION = "2020.3.48f1"

PORTRAIT_BUNDLE = re.compile(r"herofigure_a_ui_portrait_.*_img[._]assetbundle$", re.I)
SKILL_BUNDLE = re.compile(r"atlas_sa_ui_(hero)?skill[^/]*[._]assetbundle$", re.I)
PORTRAIT_TEX = re.compile(r"^A_UI_Portrait_.+_Img$")
SKILL_SPRITE = re.compile(r"^A_UI_Hero_.+_Skill\d+$")


class DirSource:
    """Loose bundle files of a pulled device folder (e.g. .../data/packages), zip-like."""

    def __init__(self, path: Path):
        self.path = path

    def namelist(self):
        return [p.name for p in self.path.iterdir() if p.is_file()]

    def read(self, name: str) -> bytes:
        return (self.path / name).read_bytes()


def iter_zips(path: Path):
    """Yield every ZipFile inside path (the file itself plus nested split APKs), or a DirSource for a folder."""
    if path.is_dir():
        yield DirSource(path)
        return
    zf = zipfile.ZipFile(path)
    yield zf
    for name in zf.namelist():
        if name.lower().endswith(".apk"):
            yield zipfile.ZipFile(zf.open(name))


def load_bundle(raw: bytes):
    start = raw.index(b"UnityFS", 1) if raw.count(b"UnityFS") > 1 else 0
    return UnityPy.load(io.BytesIO(raw[start:]))


def has_transparency(img) -> bool:
    """True when the image has any pixel with alpha < 250."""
    return "A" in img.getbands() and img.getchannel("A").getextrema()[0] < 250


def save_portrait(img, target: Path, overwrite: bool, keep_opaque: bool = False) -> str:
    """Saves a hero portrait. Returns "saved", "exists" (kept, no --overwrite) or "opaque".
    Opaque portraits (the older 1024x2048 bundles in the APK and CDN patches have a white background)
    are not written: the site puts a backdrop behind heroes, so it needs cutouts. --keep-opaque overrides."""
    if target.exists() and not overwrite:
        return "exists"
    if not keep_opaque and not has_transparency(img):
        return "opaque"
    target.parent.mkdir(parents=True, exist_ok=True)
    img.save(target)
    return "saved"


def save(img, target: Path, overwrite: bool) -> bool:
    if target.exists() and not overwrite:
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    img.save(target)
    return True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("inputs", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--overwrite", action="store_true")
    ap.add_argument("--keep-opaque", action="store_true", help="also write portraits without transparency (default: skip and list them)")
    args = ap.parse_args()

    warnings.simplefilter("ignore")
    portraits = skills = 0
    opaque: list[str] = []
    for src in args.inputs:
        for zf in iter_zips(src):
            for name in zf.namelist():
                is_portrait = PORTRAIT_BUNDLE.search(name)
                is_skill = SKILL_BUNDLE.search(name)
                if not (is_portrait or is_skill):
                    continue
                env = load_bundle(zf.read(name))
                for obj in env.objects:
                    if is_portrait and obj.type.name == "Texture2D":
                        tex = obj.read()
                        if PORTRAIT_TEX.match(tex.m_Name):
                            result = save_portrait(tex.image, args.out / "portraits" / f"{tex.m_Name}.png", args.overwrite, args.keep_opaque)
                            portraits += result == "saved"
                            if result == "opaque":
                                opaque.append(tex.m_Name)
                    elif is_skill and obj.type.name == "Sprite":
                        spr = obj.read()
                        if SKILL_SPRITE.match(spr.m_Name):
                            skills += save(spr.image, args.out / "skills" / f"{spr.m_Name}.png", args.overwrite)
        print(f"{src}: portraits={portraits} skills={skills} (cumulative new files)")
    if opaque:
        print(f"skipped {len(opaque)} portraits without transparency (white background): {', '.join(sorted(set(opaque))[:12])}"
              f"{' ...' if len(set(opaque)) > 12 else ''}\n  use the emulator's data/packages as input, or --keep-opaque")
    return 0


if __name__ == "__main__":
    sys.exit(main())
