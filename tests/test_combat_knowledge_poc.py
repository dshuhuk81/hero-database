import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from scripts.combat_knowledge.store import consolidate, guide, initialize
from scripts.combat_knowledge_poc import iter_battles


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "fights/session_chaos_20261201_154758/02_stage_5229"


def write_capture(folder, capture_id, rows, battle=True):
    folder.mkdir(parents=True)
    manifest = {"schema_version": 3, "capture_id": capture_id, "fixed_point_one": 1024}
    if battle:
        manifest["battle"] = {"mode_name": "stage", "param": "5229", "result": "victory"}
    (folder / "capture_manifest.json").write_text(json.dumps(manifest))
    (folder / "events.jsonl").write_text("".join(
        json.dumps({"seq": str(i), "ms": "1000", **row}) + "\n"
        for i, row in enumerate(rows, 1)
    ))


def lineup(hero, instance, camp="1"):
    return {"kind": "PLAYER_LINEUP", "hero": hero, "instance": instance, "camp": camp}


class CombatKnowledgePocTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_requires_attributed_early_damage(self):
        damage = {"kind": "DAMAGE", "src": "H_ZhouSi", "src_instance": "@z",
                  "src_camp": "1", "dst": "M_Target", "dst_camp": "-1",
                  "skill": "500514", "out": "1250"}
        rows = [lineup("H_ZhouSi", "@z"), damage,
                dict(damage, skill="nil", active_skill="500514"),
                dict(damage, ms="10001"), dict(damage, out="0"),
                dict(damage, src_camp="-1", src_instance="@opposing-zeus")]
        write_capture(self.root / "session_test/01_stage_5229", "early", rows)
        battle, = iter_battles([self.root])
        observed = battle["observations"]["zeus"]
        self.assertTrue(observed["eligible"])
        self.assertEqual(observed["count"], 1)
        self.assertEqual(observed["evidence"][0]["line"], 2)

    def test_single_cast_and_end_callback_are_not_a_recast(self):
        cast = {"kind": "PLAYER_SKILL", "hero": "H_KaESi", "instance": "@c",
                "camp": "1", "skill": "501214", "phase": "start"}
        rows = [lineup("H_KaESi", "@c"), cast, dict(cast, phase="end"),
                dict(cast, instance="@enemy-chaos", camp="-1", ms="3000")]
        write_capture(self.root / "session_test/01_stage_5229", "single", rows)
        battle, = iter_battles([self.root])
        observed = battle["observations"]["chaos"]
        self.assertTrue(observed["eligible"])
        self.assertEqual(observed["count"], 0)

    def test_owner_and_beneficiary_must_match(self):
        summon = {"kind": "SUMMON_CREATE", "master": "H_HaiKuiTe", "master_instance": "@h",
                  "summon": "H_HaiKuiTe_Frog", "summon_instance": "@frog", "camp": "1"}
        heal = {"kind": "HEAL", "src": "H_MaZu", "src_instance": "@m", "skill": "201334",
                "dst": "H_HaiKuiTe", "dst_instance": "@h", "effective": "1000"}
        rows = [lineup("H_HaiKuiTe", "@h"), lineup("H_MaZu", "@m"),
                lineup("H_HaiKuiTe", "@enemy", "-1"), summon, heal,
                dict(summon, master="H_Ally", master_instance="@ally", observer="H_HaiKuiTe_skill3_Model"),
                dict(heal, effective="0"), dict(heal, dst_instance="@enemy")]
        write_capture(self.root / "session_test/01_stage_5229", "targets", rows)
        battle, = iter_battles([self.root])
        for hero in ("heket", "mazu"):
            with self.subTest(hero=hero):
                self.assertEqual(battle["observations"][hero]["count"], 1)

    def test_repeated_inputs_and_session_parent_do_not_duplicate_fights(self):
        session = self.root / "session_test"
        child = session / "01_stage_5229"
        rows = [lineup("H_ZhouSi", "@z")]
        write_capture(session, "full-session", rows, battle=False)
        write_capture(child, "child", rows)
        write_capture(self.root / "copied_session/01_stage_5229", "child", rows)
        fights = list(iter_battles([self.root, child, self.root]))
        self.assertEqual([fight["capture_id"] for fight in fights], ["child"])
        self.assertFalse(fights[0]["observations"]["mazu"]["eligible"])

    def test_conflicting_capture_id_rejects_changed_events(self):
        for session, hero in (("original", "H_ZhouSi"), ("conflict", "H_KaESi")):
            write_capture(self.root / session / "01_stage_5229", "shared", [lineup(hero, "@1")])
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            list(iter_battles([self.root]))

    @unittest.skipUnless((ARCHIVE / "events.jsonl").is_file(), "local Chaos archive unavailable")
    def test_archived_observations_point_back_to_raw_rows(self):
        battle, = iter_battles([ARCHIVE])
        lines = (ARCHIVE / "events.jsonl").read_text().splitlines()
        for hero, kind in (("zeus", "DAMAGE"), ("athena", "BUFF_ADD")):
            with self.subTest(hero=hero):
                observed = battle["observations"][hero]
                self.assertGreater(observed["count"], 0)
                for evidence in observed["evidence"]:
                    row = json.loads(lines[evidence["line"] - 1])
                    self.assertEqual(row["kind"], kind)
                    self.assertEqual(str(row["seq"]), str(evidence["seq"]))


class KnowledgeStoreTests(unittest.TestCase):
    def test_reimport_is_idempotent_and_guide_only_uses_declared_claims(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        initialize(db)
        report = {"schema_version": 1, "battles": []}
        consolidate(db, report)
        first = db.execute("SELECT claim, hash FROM revision ORDER BY claim").fetchall()
        consolidate(db, report)
        self.assertEqual(db.execute("SELECT claim, hash FROM revision ORDER BY claim").fetchall(), first)
        guide_text = guide(db, "chaos")
        self.assertIn("Universal Ruin", guide_text)
        self.assertIn("chaos.skill_1@", guide_text)
        self.assertNotIn("chaos.repeat_cast_growth@", guide_text)
