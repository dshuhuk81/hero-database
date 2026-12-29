#!/usr/bin/env python3
"""Export boss rewards (Torment Rift, Grim Surge, Old God's Calamity, Old God's Return) for the site.

Usage: python3 -I scripts/export_bosses.py --global X_GLOBAL [--out out/site_data] [--icons DIR] [--art DIR]
X_GLOBAL is an unpacked Global client (client/config/... and EN_US/ language chunks),
e.g. out/emu_pull/20261123_plain/x_global.

Sources (all under client/config):
  world-boss/world_boss.json, world_boss_reward.json, world_boss_grade.json   Torment Rift
  alliance/alliance_boss/alliance_boss*.json                                 Grim Surge
  stage/old_gods/old_gods*.json                                              Old God's Calamity (Typhon)
  active/active_boss/active_boss*.json                                       Old God's Return (event)
  item.json, money_guide.json                                                reward names and icons

Rewards are written as [type, id, amount] triples; names, icons and chest contents live once in
"items" (key "type/id"). A chest with select_count > 0 lists its options in "choose".
With --icons, every referenced item icon is converted from --art (extracted ui_item PNGs) to a
96px WebP in DIR (the site uses public/items/bosses).
"""
import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from export_hero_releases_md import language_pairs  # noqa: E402

# Client boss -> site boss id (src/data/bosses.json).
SITE_IDS = {
    ("torment_rift", "1"): "isthar_vi",
    ("torment_rift", "2"): "lilith",
    ("torment_rift", "3"): "baphomet",
    ("grim_surge", "1"): "night_mare",
    ("grim_surge", "2"): "epica",
    ("old_gods_calamity", "1"): "typhoon",
}
# Old God's Return: event boss hero_id -> site boss id.
RETURN_SITE_IDS = {1000021: "jackfrost", 1000022: "nian_beast", 1000013: "typhoon"}
DEFAULT_ART = Path.home() / "Downloads/Sites/android/out/art_all/global_emu/ui_item/ui_item"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def rows(table):
    return {k: v for k, v in table.items() if not k.startswith("__") and isinstance(v, dict)}


def triple(drop):
    if isinstance(drop, dict):
        return [drop["type"], drop["id"], drop["num"]]
    return list(drop)


class Exporter:
    def __init__(self, root):
        self.cfg = root / "client/config"
        self.text = language_pairs(root / "EN_US")
        self.items = {str(v.get("item_id", k)): v for k, v in rows(load(self.cfg / "item.json")).items()}
        self.money = {str(v.get("id", k)): v for k, v in rows(load(self.cfg / "money_guide.json")).items()}
        self.used = {}
        self.unresolved = {}

    def tr(self, key, context=""):
        if not key:
            return None
        for candidate in (key, key.removeprefix("tid#"), "tid#" + key.removeprefix("tid#")):
            value = self.text.get(candidate)
            if value and value.strip():
                return value.strip()
        self.unresolved.setdefault(key, context)
        return None

    def table(self, rel):
        return rows(load(self.cfg / rel))

    def rewards(self, drops, context):
        out = [triple(d) for d in drops or []]
        for kind, rid, _ in out:
            self.note(kind, rid, context)
        return out

    def note(self, kind, rid, context):
        key = f"{kind}/{rid}"
        if key in self.used:
            return
        entry = {"name": None, "icon": None}
        self.used[key] = entry
        if kind == 103:
            row = self.items.get(str(rid))
            if row:
                entry.update(name=self.tr(row.get("name"), context), icon=row.get("icon"),
                             quality=row.get("quality"), description=self.tr(row.get("des"), context))
                if row.get("type") == 3 and row.get("select_count"):
                    options = [[int(x) for x in e.split("|")] for e in row.get("effect", [])]
                    entry["choose"] = {"count": row["select_count"], "options": options}
                    for k, i, _ in options:
                        self.note(k, i, f"{context} / chest {rid}")
        else:
            row = self.money.get(str(kind))
            if row:
                entry.update(name=self.tr(row.get("name"), context), icon=row.get("icon"))
        if not entry["name"]:
            self.unresolved.setdefault(f"drop {key}", context)

    def milestones(self, table, boss_field, boss_value, context, extra=None):
        out = []
        for r in sorted(table.values(), key=lambda r: r["damage"]):
            if str(r.get(boss_field)) != str(boss_value):
                continue
            item = {"damage": r["damage"], "rewards": self.rewards(r["reward"], context)}
            out.append(item)
        return out

    def ranks(self, table, context):
        out = []
        for r in sorted(table.values(), key=lambda r: r["rank"]["start"]):
            out.append({"from": r["rank"]["start"], "to": r["rank"]["end"],
                        "rewards": self.rewards(r["reward"], context)})
        return out

    # Torment Rift ---------------------------------------------------------
    def torment_rift(self):
        bosses = self.table("world-boss/world_boss.json")
        reward = self.table("world-boss/world_boss_reward.json")
        grades = self.table("world-boss/world_boss_grade.json")
        ladder = []
        for g in sorted(grades.values(), key=lambda g: g["id"]):
            ladder.append({
                "title": self.tr(g["title"], "torment rift grade"),
                "category": g["category"],
                "from": g["rank_min"], "to": g["rank_max"],
                "rewards": self.rewards(g["rewards"], "torment rift grade"),
                "topTeamExtra": self.rewards(g.get("top_team_extra_rewards"), "torment rift grade"),
            })
        out = []
        for key, b in sorted(bosses.items(), key=lambda kv: int(kv[0])):
            ctx = f"torment rift boss {key}"
            out.append({
                "siteId": SITE_IDS.get(("torment_rift", key)),
                "clientName": self.tr(b["boss_name"], ctx),
                "mode": "torment_rift",
                "damageMilestones": self.milestones(reward, "boss_id", key, ctx),
                "dailyRanks": ladder,
            })
        return out

    # Grim Surge -----------------------------------------------------------
    def grim_surge(self):
        bosses = self.table("alliance/alliance_boss/alliance_boss.json")
        reward = self.table("alliance/alliance_boss/alliance_boss_reward.json")
        history = self.table("alliance/alliance_boss/alliance_boss_history_reward.json")
        out = []
        for key, b in sorted(bosses.items(), key=lambda kv: int(kv[0])):
            ctx = f"grim surge boss {key}"
            out.append({
                "siteId": SITE_IDS.get(("grim_surge", key)),
                "clientName": None,  # no English name row for the Grim Surge boss ids
                "mode": "grim_surge",
                "dailyAttempts": b.get("times"),
                "unlockCost": b.get("cost") or 0,
                "showRewards": self.rewards(b.get("show_rewards"), ctx),
                "damageMilestones": [m for m in self.milestones(reward, "boss_id", key, ctx) if m["rewards"]],
                "recordMilestones": self.milestones(history, "boss_id", key, ctx),
            })
        return out

    # Old God's Calamity (Typhon) ------------------------------------------
    def old_gods_calamity(self):
        stages = self.table("stage/old_gods/old_gods.json")
        bosses = self.table("stage/old_gods/old_gods_boss.json")
        ranks = rows(load(self.cfg / "stage/old_gods/old_gods_boss_rank.json"))
        awakenings = []
        for key, s in sorted(stages.items(), key=lambda kv: int(kv[0])):
            ctx = f"old gods {key}"
            boss = bosses.get(str(s["boss_id"]), {})
            awakenings.append({
                "index": int(key),
                # stage ids are chapter*100+stage; the boss locks the first stage after the cleared chapter
                "afterChapter": s["limited_stage_id"] // 100 - 1 if s.get("limited_stage_id") else None,
                "dailyAttempts": s.get("daily_challenge_time"),
                "bossMaxHp": boss.get("boss_max_hp"),
                "showRewards": self.rewards(s.get("reward_show"), ctx),
                "ranks": self.ranks(rows(ranks.get(str(s["boss_id"]), {})), ctx),
            })
        first = bosses.get("1", {})
        return [{
            "siteId": SITE_IDS[("old_gods_calamity", "1")],
            "clientName": self.tr(first.get("boss_name"), "old gods"),
            "mode": "old_gods_calamity",
            "awakenings": awakenings,
        }]

    # Old God's Return (weekly event, rotates Jack Frost / Nian Beast / Typhon) ----
    def old_gods_return(self):
        """One entry per boss. Each boss appears in several event ids; the latest id that has
        reward rows is used. Event ids without rows (future weeks) are only counted."""
        base = "active/active_boss/"
        events = self.table(base + "active_boss.json")
        server = rows(load(self.cfg / (base + "active_boss_damage_reward.json")))
        final = rows(load(self.cfg / (base + "active_boss_rank.json")))
        by_boss = {}
        for aid, e in sorted(events.items(), key=lambda kv: int(kv[0])):
            if e.get("red_dot") != "active_boss":
                continue  # festival variants (active_hundred_boss) are a different event
            by_boss.setdefault(e["hero_id"], []).append((aid, e))
        out = []
        for hero_id, entries in by_boss.items():
            with_data = [(aid, e) for aid, e in entries if aid in server or aid in final]
            if not with_data:
                continue
            aid, e = with_data[-1]
            ctx = f"old god's return {aid}"
            name = self.tr(e["boss_name"], ctx)
            out.append({
                "siteId": RETURN_SITE_IDS.get(hero_id),
                "clientName": name,
                "mode": "old_gods_return",
                "eventId": int(aid),
                "eventIds": [int(a) for a, _ in entries],
                "cost": self.rewards([e["cost"]], ctx)[0] if e.get("cost") else None,
                "serverMilestones": self.milestones(rows(server.get(aid, {})), "active_id", aid, ctx),
                "finalRanks": self.ranks(rows(final.get(aid, {})), ctx),
            })
        return out


def mode_info(ex):
    tr = ex.tr
    return {
        "torment_rift": {"name": tr("WORLD_BOSS_TITLE"), "help": tr("WorldBossHelp_2"),
                         "unlock": tr("QuestLifeName_39"),
                         "attemptCost": triple(load(ex.cfg / "world-boss/world_boss_constant.json")["reset_challenge_cost"])},
        "grim_surge": {"name": tr("Alliance_Boss"), "help": tr("Help_Allinance_Boss_2")},
        "old_gods_calamity": {"name": tr("OLD_GODS_MAIN_TITLE"), "help": tr("Help_OldGods_Content")},
        "old_gods_return": {"name": tr("active_boss_title"), "help": tr("ActiveBossHelp_Content")},
    }


def write_icons(items, art, target):
    from PIL import Image
    target.mkdir(parents=True, exist_ok=True)
    missing = []
    for entry in items.values():
        icon = entry.get("icon")
        if not icon:
            continue
        src = art / f"{icon}.png"
        if not src.exists():
            missing.append(icon)
            continue
        img = Image.open(src).convert("RGBA")
        img.thumbnail((96, 96), Image.LANCZOS)
        img.save(target / f"{icon}.webp", "WEBP", quality=88, method=6)
    return missing


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--global", dest="glob", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("out/site_data"))
    ap.add_argument("--icons", type=Path, help="write 96px WebP reward icons here")
    ap.add_argument("--art", type=Path, default=DEFAULT_ART, help="extracted ui_item PNGs")
    args = ap.parse_args()
    ex = Exporter(args.glob)
    bosses = ex.torment_rift() + ex.grim_surge() + ex.old_gods_calamity() + ex.old_gods_return()
    data = {
        "generatedAt": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "client": "global",
        "source": str(args.glob),
        "modes": mode_info(ex),
        "bosses": bosses,
        "items": dict(sorted(ex.used.items())),
        "unresolved": [{"key": k, "where": v} for k, v in sorted(ex.unresolved.items())],
    }
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / "bosses.global.json"
    target.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {target}: {len(bosses)} bosses, {len(data['items'])} items, unresolved {len(data['unresolved'])}")
    if args.icons:
        missing = write_icons(data["items"], args.art, args.icons)
        print(f"icons -> {args.icons}" + (f", missing: {', '.join(missing)}" if missing else ""))


if __name__ == "__main__":
    main()
