#!/usr/bin/env python3
"""Aggregate the mercenary export into per-hero "what top players use" data for the site.

Input : $ANDROID_DATA_DIR/out/mercenaries/mercenaries_all.json   (export_mercenaries.py build)
Output: src/data/generated/player-builds.json                     (committed, shown on hero pages)

Per hero (site hero id): the stronger half of the sampled players (by combat power) is used.
  artifacts: per slot 1-4, the four most used effects with their share of those players
  virtues  : the six most used virtue sets / virtues with typical piece count and share
Heroes with fewer than MIN_SAMPLE sampled players are skipped. No player names or ids are written.

Usage: tools/android/run.sh export_player_builds.py [--min-sample 8] [--out <file>]
"""
from __future__ import annotations

import argparse
import collections
import json
import os
import re
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
DATA_DIR = Path(os.environ.get("ANDROID_DATA_DIR", Path.home() / "Downloads/Sites/android"))
SRC = DATA_DIR / "out" / "mercenaries" / "mercenaries_all.json"
ROMAN = re.compile(r" (I|II|III|IV)$")


def load_repo(rel: str):
    return json.loads((REPO / rel).read_text())


def pct(n: int, total: int) -> int:
    return round(100 * n / total)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-sample", type=int, default=8)
    ap.add_argument("--out", default=str(REPO / "src/data/generated/player-builds.json"))
    args = ap.parse_args()

    mapping = load_repo("src/data/game_id_mapping.json")
    to_site = {}
    for site_id, m in mapping.items():
        for gid in (m.get("all_game_hero_ids") or [m.get("game_hero_id")]):
            if gid and not m.get("alias_of"):
                to_site.setdefault(gid, site_id)
    stats = load_repo("src/data/artifact-recipe.json")["STAT"]
    virtues = load_repo("src/data/virtues.json")

    # Single virtues the site list does not have yet: picture files in public/images/virtues
    # (the "Thing" art of the client's collection item, see public/images/virtues/*_elite.png).
    extra_icons = {"Valor": "gold", "Temperance": "gold"}

    def icon_for(name: str):
        """Site virtue piece used as the picture: the set's II piece, else the first matching piece."""
        if name in extra_icons:
            return {"name": name, "rarity": extra_icons[name]}
        for cand in (name + " II", name):
            hit = next((v for v in virtues if v["name"] == cand), None)
            if hit:
                return {"name": hit["name"], "rarity": hit["rarity"]}
        hit = next((v for v in virtues if ROMAN.sub("", v["name"]) == name), None)
        return {"name": hit["name"], "rarity": hit["rarity"]} if hit else None

    result, skipped = {}, []
    for entry in json.loads(SRC.read_text()):
        site_id = to_site.get(entry["hero_id"])
        owners = sorted(entry["owners"], key=lambda o: -o["combat"])
        if not site_id or len(owners) < args.min_sample:
            skipped.append((entry["hero"], len(owners)))
            continue
        top = owners[: max(args.min_sample, len(owners) // 2)]
        artifacts = {}
        for slot in range(1, 5):
            count = collections.Counter()
            for o in top:
                for a in o["artifacts"]:
                    if a["slot"] == slot:
                        for e in a["effects"]:
                            count[str(e["id"])] += 1
            artifacts[str(slot)] = [
                {"id": int(eid), "name": stats[eid]["n"], "pct": pct(n, len(top))} for eid, n in count.most_common(4) if eid in stats
            ]
        with_virtues = [o for o in top if o["virtues"]]
        use = collections.defaultdict(list)
        for o in with_virtues:
            per = collections.Counter(ROMAN.sub("", i["name"]) for i in o["virtues"]["items"])
            for k, v in per.items():
                use[k].append(v)
        rows = sorted(use.items(), key=lambda kv: (-len(kv[1]), kv[0]))[:6]
        result[site_id] = {
            "sample": len(top),
            # virtue shares are taken over the top players that have virtues equipped
            "virtueSample": len(with_virtues),
            "artifacts": artifacts,
            "virtues": [
                {"name": k, "pieces": collections.Counter(v).most_common(1)[0][0],
                 "pct": pct(len(v), len(with_virtues)), "icon": icon_for(k)}
                for k, v in rows
            ] if len(with_virtues) >= args.min_sample else [],
        }
    Path(args.out).write_text(json.dumps(dict(sorted(result.items())), indent=1, ensure_ascii=False) + "\n")
    # Distinct players whose heroes were read (shown as "Based on N players" on /player-builds).
    players = {o["uid"] for entry in json.loads(SRC.read_text()) for o in entry["owners"]}
    meta = Path(args.out).with_name("player-builds-meta.json")
    meta.write_text(json.dumps({"players": len(players)}, indent=1) + "\n")
    print(f"{len(players)} distinct players -> {meta}")
    print(f"{len(result)} heroes written to {args.out}; skipped (too few samples or unmapped): {len(skipped)}")
    for name, n in skipped:
        print(f"  skipped {name}: {n}")


if __name__ == "__main__":
    main()
