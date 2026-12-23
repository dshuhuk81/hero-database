"""Export the Hallowed Arklash event (internal name "seawar") to src/data/seawar.json.

Usage: tools/android/run.sh export_seawar.py --global <plain>/x_global --out <repo>/src/data/seawar.json

Every value is copied from the client config, every name from its EN_US texts. Boards and quests only
exist for runs that already started, so each block uses the newest run that has data.
"""
import argparse
import json
import re
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_events import language_pairs  # noqa: E402

RUN_PREFIX = "201160"
ITEM, HERO = 103, 101
ATTR_NAMES = {
    1: "Hp", 2: "ArmorPiercing", 3: "Explosion", 4: "Hardness", 5: "Thickness", 6: "HpRecovery",
    7: "MiningEfficiency", 8: "MiningCapacity", 9: "PlunderEfficiency", 10: "AdvancedMiningEfficiency",
    11: "Cannon", 12: "Shield", 13: "Stamina", 14: "StaminaRecovery",
}
STAT_KEYS = {
    1: "hp", 2: "atk1", 3: "atk2", 4: "def1", 5: "def2", 6: "hp_restore", 7: "prod_rate", 8: "prod_limit",
    9: "rape_rate", 10: "prod_limit_sp", 11: "atk_num", 12: "def_shield", 13: "power_limit", 14: "power_restore",
}
RESOURCES = {203: "ore", 204: "rareOre", 205: "stamina", 15: "gems"}
SHIP_PARTS = {1: "sails", 2: "bow", 3: "hull", 4: "cannons"}
QUEST_GROUPS = {1: "Ship level-ups", 2: "Modification level", 3: "Total modifications", 4: "Plunder others", 5: "Get plundered"}


def rows(table):
    return [v for v in table.values() if isinstance(v, dict)]


class Exporter:
    def __init__(self, root):
        self.config = root / "client/config"
        self.texts = language_pairs(root / "EN_US")
        self.items = self.load("item.json")

    def load(self, name):
        return json.loads((self.config / name).read_text())

    def text(self, key):
        value = self.texts.get(key)
        if not value:
            raise SystemExit(f"missing EN_US text: {key}")
        return re.sub(r"<[^>]+>", "", value).strip()

    def reward(self, raw):
        if isinstance(raw, list):
            raw = {"type": raw[0], "id": raw[1], "num": raw[2]}
        kind, rid = raw["type"], raw.get("id", 0)
        if kind == ITEM:
            name = self.text(self.items[str(rid)]["name"])
        elif kind == HERO:
            name = self.text(f"tid#HeroName_{rid}")
        else:
            name = self.text(f"tid#MoneyName_{kind}")
        return {"name": name, "num": raw["num"]}

    def rewards(self, raw):
        return [self.reward(r) for r in raw]

    def newest(self, name):
        table = self.load(name)
        run = max(k for k in table if k.startswith(RUN_PREFIX))
        return rows(table[run])

    def ship_levels(self):
        out, total = [], 0
        for r in sorted(rows(self.load("seawar/seawar_ship_level.json")), key=lambda r: r["LV"]):
            cost = r["cost"]["num"] if r.get("cost") else None
            out.append({
                "level": r["LV"], "upgradeCost": {"resource": "ore", "num": cost} if cost else None,
                "cumulativeOre": total, "hp": r["hp"], "armorPiercing": r["atk1"], "explosion": r["atk2"],
                "hardness": r["def1"], "thickness": r["def2"], "hpRecovery": r["hp_restore"],
                "miningEfficiency": r["prod_rate"],
            })
            total += cost or 0
        return out

    def talents(self):
        levels = self.load("seawar/seawar_ship_level.json")
        first, last = levels["1"], levels[max((k for k in levels if k.isdigit()), key=int)]
        icons = {r["attr_id"]: r for r in rows(self.load("seawar/seawar_talent_enum.json"))}
        kinds = {r["type_id"]: self.text(r["des_txt"]) for r in rows(self.load("seawar/seawar_talent_type_enum.json"))}
        out = []
        for group, table in self.load("seawar/seawar_ship_talent_level.json").items():
            if not isinstance(table, dict):
                continue
            entries = sorted(rows(table), key=lambda r: r["talent_lv"])
            attr = entries[0]["attr"]
            icon = Path(icons[attr]["icon_path"]).stem.replace("A_UI_Seawar_Skill_", "").lower()
            base, top = first.get(STAT_KEYS[attr], 0), last.get(STAT_KEYS[attr], 0)
            replaces = attr == 14
            label = "Stamina Recovery" if replaces else re.sub(r"\s*\+?%s.*$", "", self.text(icons[attr]["des_txt"]))
            out.append({
                "group": int(group), "attrName": ATTR_NAMES[attr], "label": label,
                "description": self.text(icons[attr]["des"]), "category": kinds[entries[0]["type"]],
                "icon": f"/seawar/icons/{icon}.webp", "replacesBase": replaces,
                "shipBase": base, "shipMax": top,
                "totalMax": entries[-1]["value"] if replaces else top + entries[-1]["value"],
                "maxLevel": entries[-1]["talent_lv"], "costResource": RESOURCES[entries[0]["cost"]["type"]],
                "totalCost": sum(e["cost"]["num"] for e in entries),
                "levels": [{"level": e["talent_lv"], "requiredShipLevel": e["necessary_lv"],
                            "cost": e["cost"]["num"], "value": e["value"]} for e in entries],
            })
        return out

    def visuals(self):
        return [{"part": SHIP_PARTS[r["id"]],
                 "drivenBy": [ATTR_NAMES.get(a, "shipLevel") for a in r["attr_type"]],
                 "stageThresholds": r["lv"],
                 # The cannon art starts at stage 1: stage 0 is empty_img.
                 "images": [None if p == "empty_img" else
                            f"/seawar/ship-{SHIP_PARTS[r['id']]}-{i if r['res_path'][0] == 'empty_img' else i + 1}.webp"
                            for i, p in enumerate(r["res_path"])]}
                for r in rows(self.load("seawar/seawar_ship_avatar.json")) if r["id"] in SHIP_PARTS]

    def boards(self):
        reward_table = self.load("active/active_leaderboard_reward.json")
        run = max(k for k in reward_table if k.startswith(RUN_PREFIX))
        out = []
        for t in sorted(rows(self.load("active/active_leaderboard_type.json")[run]), key=lambda t: t["display_order"]):
            ranks = sorted(rows(reward_table[run][str(t["id"])]), key=lambda r: r["rank"]["start"])
            out.append({"name": self.text(t["tab_name"]), "score": self.text(t["score_desc"]),
                        "scope": "personal" if t["entity_type"] == 1 else "mindsea",
                        "ranks": [{"start": r["rank"]["start"], "end": r["rank"]["end"],
                                   "rewards": self.rewards(r["reward"])} for r in ranks]})
        return out

    def quests(self):
        groups = {}
        for q in self.newest("active/active_recurring_quest_detail.json"):
            groups.setdefault(q["group_id"], []).append({"target": q["target_value"], "rewards": self.rewards(q["reward"])})
        return [{"name": QUEST_GROUPS[g], "steps": steps} for g, steps in groups.items()]

    def exchange(self):
        return [{"limit": r["limit_times"] if r["limit_times"] < 999 else None, "cost": self.rewards(r["cost_reward"]),
                 "reward": self.rewards(r["reward"])} for r in self.newest("active/active_exchange.json")]

    def battle_pass(self):
        quests = [{"name": self.text(q["name"]).replace("%s", f"{q['target_value']:,}"), "exp": q["exp"],
                   "daily": q["type"] == 1} for q in self.newest("charge/battlepass/battlepass_quest.json")]
        levels = self.newest("charge/battlepass/battlepass_level.json")
        return {"name": self.text("ACTIVE_SEAWAR_BATTLEPASS"), "expPerLevel": levels[0]["upgrade_exp"],
                "levelCost": self.rewards(levels[0]["upgrade_item"]), "quests": quests,
                "levels": [{"level": r["id"], "free": self.rewards(r["free_reward"]), "paid": self.rewards(r["pay_reward"]),
                            "premium": self.rewards(r["super_reward"])} for r in levels]}

    def summon(self):
        table = self.load("active/active_gacha_optional/active_gacha_optional.json")
        setup = table[max(k for k in table if k.startswith(RUN_PREFIX))]
        rates = []
        for line in self.text("Seawar_help_gacha_Contet").splitlines():
            m = re.match(r"(.+?) x(\d+)-+>([\d.]+)%", line)
            if m:
                rates.append({"name": m[1], "num": int(m[2]), "percent": float(m[3])})
        rates[0]["name"] = "Featured deity"  # the text names the first run's hero
        return {"cost": self.reward(setup["cost"]), "guarantee": setup["star_minimum_times"],
                "freeSummons": setup["lifetime_free_count"], "rates": rates}

    def packs(self):
        return [{"name": self.text(r["name"]), "dailyLimit": r["buy_amount"],
                 "gemCost": r["cost_reward"][0]["num"] if r["cost_reward"][0]["type"] == 107 else None,
                 "rewards": self.rewards(r["reward"])} for r in self.newest("active/active_recharge_shop.json")]

    def constants(self):
        c = self.load("seawar/seawar_constant.json")
        steps = self.load("common/renovate.json")["15"]
        bought = range(1, c["refresh_count_daily_purchase_limit"] + 1)
        gem_costs = [next(cost[2] for upto, cost in zip(steps["count_list"], steps["cost"]) if n <= upto) for n in bought]
        return {"refreshGemCosts": gem_costs, "unprotectionLevel": c["unprotection_lv"], "shieldDuration": c["shield_duration"],
                "roundsPerBattle": c["attack_num_per_battle"], "fiveAttackStaminaLimit": c["continuous_attack_limit"],
                "refreshEnemyNum": c["refresh_enemy_num"], "dailyFreeRefreshCount": c["daily_refresh_enemy_count"],
                "refreshPurchaseLimitPerDay": c["refresh_count_daily_purchase_limit"],
                "pearlsPerSearch": c["radar_count_price"]["num"], "hpPerPearl": c["gold_hp_exchange_rate"],
                "pearlsPerStamina": c["gold_power_exchange_rate"], "battleRecordLimit": c["user_battle_record_limit"],
                "mindseaRecordLimit": c["alliance_battle_record_limit"], "recentAttackerLimit": c["user_be_attacked_record_limit"]}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--global", dest="root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    e = Exporter(a.root)
    data = {"meta": {"captured": date.today().isoformat(), "generatedBy": "tools/android/scripts/export_seawar.py"},
            "constants": e.constants(), "shipLevels": e.ship_levels(), "talents": e.talents(), "shipVisuals": e.visuals(),
            "boards": e.boards(), "quests": e.quests(), "exchange": e.exchange(), "battlePass": e.battle_pass(),
            "summon": e.summon(), "packs": e.packs()}
    a.out.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print({k: len(v) for k, v in data.items()})


if __name__ == "__main__":
    main()
