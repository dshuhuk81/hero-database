import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from scripts.combat_knowledge.store import consolidate, guide, initialize
from scripts.combat_knowledge_poc import heal_opportunity, iter_battles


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
        self.assertTrue(observed["signal_observed"])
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
        self.assertTrue(observed["signal_observed"])
        self.assertEqual(observed["count"], 0)

    def test_eligibility_is_decided_before_outcome(self):
        callback = {"kind": "HEAL", "src": "H_MaZu", "src_instance": "@m", "dst_instance": "@h",
                    "skill": "201334", "max_hp": 100, "before": 20}
        for change, expected in [
            ({"after": 40}, "confirmed"), ({"after": 20}, "failed"),
            ({"after": None}, "unobservable"), ({"before": 100}, "ineligible"),
            ({"before": None}, "ambiguous"),
        ]:
            with self.subTest(change=change):
                self.assertEqual(heal_opportunity(dict(callback, **change), {"1"}, {"1"}), expected)
        self.assertEqual(heal_opportunity(callback, {"1"}, set()), "ambiguous")

    def test_venus_requires_instance_bound_immunity_id_and_self_application(self):
        binding = dict(kind="FEATURE_INIT", feature="H_WeiNaSi_skill0_Model",
                       hero="H_WeiNaSi", camp="1", instance="v", self_state="invincibleBuffId:81")
        buff = dict(kind="BUFF_ADD", src="H_WeiNaSi", dst="H_WeiNaSi", src_instance="v",
                    dst_instance="v", id="81", via="data")
        rows = [binding, dict(buff, id="118"), dict(buff, src="H_Ally"), dict(buff, via="id"),
                dict(buff, dst_instance="other"), buff]
        write_capture(self.root / "session_test/01", "venus-test", rows)
        battle, = iter_battles([self.root])
        observed = battle["observations"]["venus"]
        self.assertEqual(observed["count"], 1)
        self.assertEqual(observed["evidence"][0]["feature_line"], 1)
        self.assertEqual(observed["evidence"][0]["line"], 6)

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
        self.assertFalse(fights[0]["observations"]["mazu"]["signal_observed"])

    def test_identical_settings_are_one_observed_context(self):
        for i, (mode, level) in enumerate([("stage", "100"), ("stage", "100"), ("tower", "200")]):
            folder = self.root / "session" / str(i)
            row = dict(lineup("H_ZhouSi", "@z"), level=level, seq=str(i))
            write_capture(folder, str(i), [row])
            path = folder / "capture_manifest.json"
            manifest = json.loads(path.read_text())
            manifest["battle"].update(mode_name=mode, replay="true")
            path.write_text(json.dumps(manifest))
        contexts = [b["context"] for b in iter_battles([self.root])]
        self.assertEqual(len(contexts), 3)
        self.assertEqual({(c["mode"], c["recorded_lineup_rows"][0]["level"]) for c in contexts},
                         {("stage", "100"), ("tower", "200")})
        self.assertTrue(all(c["client_build"] is None and c["replay"] == "true" for c in contexts))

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

    def test_skill_change_revises_dependent_hypothesis_and_retains_history(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        initialize(db)
        report = {"schema_version": 1, "battles": []}
        catalog = {"version": 1, "bindings": {"chaos": ["skill_1", "growth"]},
                   "templates": {"growth": {"trigger": "recast"}}}
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "src/data/heroes/chaos.json"
            path.parent.mkdir(parents=True)
            for statement in ["Historical wording", "Revised wording"]:
                skill = {"id": "skill_1", "name": "Universal Ruin", "description": statement}
                path.write_text(json.dumps({"skills": [skill]}))
                consolidate(db, report, root=Path(temp), catalog=catalog)
            revisions = db.execute("SELECT body FROM revision WHERE claim='chaos.growth'").fetchall()
            self.assertEqual(len({json.loads(row[0])["depends_on"][0]["revision"] for row in revisions}), 2)
            self.assertIn("Revised wording", guide(db, "chaos"))
            self.assertNotIn("Historical wording", guide(db, "chaos"))
