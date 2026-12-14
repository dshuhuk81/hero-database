"""Offline tests for extract_team_boss_fight.py: ring-buffer parsing, anonymizing, idempotent saving."""
import json
import tempfile
import unittest
from pathlib import Path

import extract_team_boss_fight as fight

UID, NAME = 10522460938, "SomePlayer"


def params():
    def stat(atk):
        return {"hp": 0, "atk": atk, "defense": 5, "cure": 1, "curMaxHp": 100}

    hero = {"id": 5005, "evo": 16, "exclusive_equip_level": 41, "combat": 9, "buffs": [201300004], "skill": {"1": 500514}}
    return {
        "result": 1,
        "mode": 82,
        "battleData": {
            "common": {
                "param": 201300004,
                "sub_param": 4,
                "attacker_user": {"uid": UID, "name": NAME, "avatar": "76", "frame": 1},
            },
            "output": {"rounds": [{
                "battle_cost_time": 15.5,
                "frame": 242,
                "attacker_team": {"team": [f"{UID}-1-a", f"{UID}-2-b"], "heros": {f"{UID}-1-a": hero, f"{UID}-2-b": {**hero, "id": 4005}}},
                "attacker_stats": {f"{UID}-1-a": stat(900), f"{UID}-2-b": stat(100)},
                "defender_team": {"heros": {"20734-4": {"id": 2005, "lv": 300, "evo": 18, "combat": 1, "skill": {}, "buffs": [119]}}},
                "defender_stats": {"20734-4": {"hp": 5, "curMaxHp": 1000}},
            }]},
        },
    }


def breadcrumb(timestamp, message):
    return json.dumps({"timestamp": timestamp, "message": message, "category": "unity.logger"}, separators=(",", ":"))


def log_bytes():
    marker = fight.MARKER + json.dumps(params(), separators=(",", ":")) + "])"
    entries = [
        breadcrumb("2026-12-14T09:24:25.000Z", "[UI] something else"),
        breadcrumb("2026-12-14T09:24:26.154Z", marker),
        breadcrumb("2026-12-14T09:24:26.154Z", marker),  # logged twice by the client
    ]
    # binary ring-buffer padding and a half-overwritten entry in front
    return b"\x00\x01garbage" + b'{"timestamp":"2026-12-14T09:' + b"\x00" + "".join(entries).encode()


class TeamBossFightTests(unittest.TestCase):
    def test_finds_settlement_once_in_a_dirty_ring_buffer(self):
        found = list(fight.settlement_entries(log_bytes()))
        self.assertEqual(len(found), 2)  # duplicates are removed later by save_fights
        self.assertEqual(found[0][1]["battleData"]["common"]["sub_param"], 4)

    def test_save_is_anonymous_and_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            self.assertEqual(fight.save_fights(log_bytes(), out), (1, 0))
            self.assertEqual(fight.save_fights(log_bytes(), out), (0, 1))
            folder = out / "session_teamboss_20261214" / "fight_092426"
            text = (folder / "battle_data.json").read_text() + (folder / "summary.json").read_text()
            self.assertNotIn(str(UID), text)
            self.assertNotIn(NAME, text)
            summary = json.loads((folder / "summary.json").read_text())
            self.assertEqual(summary["totalDamage"], 1000)
            self.assertEqual(summary["totalDamageDisplayed"], 0)  # 1000 // 1024
            self.assertEqual(summary["team"][0]["damageShare"], 0.9)
            self.assertEqual(summary["boss"]["heroGameId"], 2005)
            self.assertEqual((summary["activeId"], summary["day"]), (201300004, 4))


if __name__ == "__main__":
    unittest.main()
