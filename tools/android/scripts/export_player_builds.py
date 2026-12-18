#!/usr/bin/env python3
"""Aggregate the mercenary export into per-hero "what top players use" data for the site.

Input : $ANDROID_DATA_DIR/out/mercenaries/mercenaries_all.json   (export_mercenaries.py build)
Output: src/data/generated/player-builds.json                     (committed, shown on hero pages)

Per hero (site hero id): the stronger half of the sampled players (by combat power) is used.
  artifacts: per slot 1-4, the four most used effects with their share of those players
  virtues  : the six most used virtue sets / virtues with typical piece count and share
  virtueBuilds: up to three representative virtue builds (real, anonymous loadouts: set, piece names
             and the piece shapes from the client) with how many players run this or a very similar
             build. Only players on the highest ascension grid (Divine V, evo 18) are used, so every
             build is guaranteed to fit that grid. Exact identical loadouts are too rare to count,
             so players are grouped by set-level similarity (see pick_builds).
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


BUILD_SIMILAR = 0.7   # share of pieces two loadouts must have in common to count as "similar"
BUILD_MAX = 3
BUILD_EVO = 18        # Divine V; the lower grids are derived on the site
BUILD_MIN_PLAYERS = 5
COLLECTION_DIR = DATA_DIR / "out/global_plain/unpacked/config/client/config/collection"


def load_shapes() -> dict[int, list[list[int]]]:
    """Client item id -> piece shape as a 0/1 matrix (same format as virtues.json `shape`)."""
    items = json.loads((COLLECTION_DIR / "collection.json").read_text())
    shapes = json.loads((COLLECTION_DIR / "collection_shape.json").read_text())
    out = {}
    for key, item in items.items():
        if not isinstance(item, dict) or str(item.get("shape_id")) not in shapes:
            continue
        cells = [(c["row"], c["col"]) for c in shapes[str(item["shape_id"])]["shape"]]
        rows, cols = max(r for r, _ in cells) + 1, max(c for _, c in cells) + 1
        out[int(key)] = [[1 if (r, c) in cells else 0 for c in range(cols)] for r in range(rows)]
    return out


def similarity(a: collections.Counter, b: collections.Counter) -> float:
    """Pieces per set the two loadouts share, relative to the larger loadout (0..1)."""
    common = sum(min(a[k], b[k]) for k in a)
    return common / max(sum(a.values()), sum(b.values()))


def pick_builds(players: list[dict], total: int, icon_for, shapes, set_names: set[str]) -> list[dict]:
    """Representative builds: repeatedly take the real loadout that is similar to the most
    not-yet-covered players, and report that loadout with the number of players it stands for.
    Similarity only looks at the core: sets with at least two pieces (those that give a bonus).
    Single virtues and lone set pieces vary too much between players to say anything about a build."""
    def core(owner):
        per = collections.Counter(ROMAN.sub("", i["name"]) for i in owner["virtues"]["items"])
        return collections.Counter({k: v for k, v in per.items() if k in set_names and v >= 2})

    loads = [(core(o), o) for o in players]
    loads = [(c, o) for c, o in loads if c]
    left = list(range(len(loads)))
    builds = []
    while left and len(builds) < BUILD_MAX:
        best, best_cover = None, []
        for i in left:
            cover = [j for j in left if similarity(loads[i][0], loads[j][0]) >= BUILD_SIMILAR]
            # tie-break: fuller loadout first, then stable by set names
            key = (len(cover), sum(loads[i][0].values()))
            if best is None or key > (len(best_cover), sum(loads[best][0].values())):
                best, best_cover = i, cover
        if len(best_cover) < 2 and builds:
            break
        _, owner = loads[best]
        counts = collections.Counter(ROMAN.sub("", i["name"]) for i in owner["virtues"]["items"])
        names = collections.defaultdict(list)
        for it in sorted(owner["virtues"]["items"], key=lambda i: i["name"]):
            names[ROMAN.sub("", it["name"])].append({"name": it["name"], "shape": shapes[it["id"]]})
        builds.append({
            "players": len(best_cover),
            "pct": pct(len(best_cover), total),
            "sets": [
                {"name": k, "pieces": counts[k], "items": names[k], "icon": icon_for(k)}
                for k in sorted(counts, key=lambda k: (-counts[k], k))
            ],
        })
        left = [j for j in left if j not in best_cover]
    return builds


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

    shapes = load_shapes()
    set_names = {v["set"] for v in virtues if v.get("type") == "set" and v.get("set")}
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
        divine5 = [o for o in with_virtues if o["evo"] == BUILD_EVO and o["virtues"]["items"]]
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
            "virtueBuilds": pick_builds(divine5, len(divine5), icon_for, shapes, set_names)
            if len(divine5) >= BUILD_MIN_PLAYERS else [],
            "buildSample": len(divine5),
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
