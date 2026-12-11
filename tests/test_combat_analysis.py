import json
import tempfile
import unittest
from pathlib import Path

from combat_analysis import analyze, compare, rebuild, save_report
from hero_combat_capture import FightSplitter, lua_probe


class CombatAnalysisTests(unittest.TestCase):
    def setUp(self):
        self.meta = {
            "schema_version": 2,
            "capture_id": "zaojun_fixture",
            "hero_repo": str(Path(__file__).resolve().parents[1]),
            "hero": {
                "id": 4013,
                "slug": "zaojun",
                "name": "Zaojun",
                "runtime_identity": "H_ZaoJun",
            },
            "experiment": {
                "name": "fixture", "variant": "bond-dies", "repeat": 1,
                "mode": "pve", "stage": "fixture-stage", "opponent": "fixture-team",
                "lineup": "Zaojun, Ally", "formation": "Zaojun back",
                "automation": "auto", "client_build": "test",
            },
        }
        self.rows = [
            {"ms": "0", "kind": "READY"},
            {"ms": "0", "kind": "DAMAGE_HOOK", "normal": "true", "true_damage": "true"},
            {"ms": "0", "kind": "PLAYER_LINEUP", "hero": "H_ZaoJun", "instance": "@1", "camp": "1", "position": "0,0,2", "max_hp": "10000", "atk": "1000"},
            {"ms": "0", "kind": "PLAYER_LINEUP", "hero": "H_Ally", "instance": "@2", "camp": "1", "position": "0,0,1", "max_hp": "20000", "atk": "500"},
            {"ms": "0", "kind": "PLAYER_LINEUP", "hero": "H_Enemy", "instance": "@9", "camp": "2", "position": "0,0,-1", "max_hp": "30000", "atk": "500"},
            {"ms": "100", "kind": "BUFF_ADD", "id": "40133401", "src": "H_ZaoJun", "src_instance": "@1", "src_camp": "1", "dst": "H_Ally", "dst_instance": "@2", "dst_camp": "1", "skill": "skill4"},
            {"ms": "900", "kind": "ENERGY_CHANGE", "hero": "H_Ally", "instance": "@2", "camp": "1", "spent": "1000", "gained": "0", "actual": "-1000"},
            {"ms": "1000", "kind": "ENERGY_CHANGE", "hero": "H_ZaoJun", "instance": "@1", "camp": "1", "reason": "ultimate_clear", "spent": "1000", "gained": "0"},
            {"ms": "1000", "kind": "PLAYER_SKILL", "phase": "start", "hero": "H_ZaoJun", "instance": "@1", "camp": "1", "skill": "skill1", "state": "skill"},
            {"ms": "1200", "kind": "DAMAGE", "src": "H_ZaoJun", "src_instance": "@1", "src_camp": "1", "dst": "H_Enemy", "dst_instance": "@9", "dst_camp": "2", "active_skill": "skill1", "out": "5000"},
            {"ms": "1300", "kind": "HEAL", "src": "H_ZaoJun", "src_instance": "@1", "dst": "H_Ally", "dst_instance": "@2", "skill": "401364", "effective": "1200"},
            {"ms": "1400", "kind": "HEAL", "src": "H_Ally", "src_instance": "@2", "dst": "H_ZaoJun", "dst_instance": "@1", "skill": "ally_heal", "effective": "700"},
            {"ms": "1500", "kind": "PLAYER_SKILL", "phase": "end", "hero": "H_ZaoJun", "instance": "@1", "camp": "1", "skill": "skill1", "state": "idle"},
            {"ms": "2000", "kind": "FEATURE_ENTER", "hero": "H_ZaoJun", "instance": "@1", "camp": "1", "feature": "H_ZaoJun_skill1_Model", "method": "afterAttack", "killer": "H_ZaoJun", "killer_atk": "1000", "killer_max_hp": "10000", "victim": "H_Enemy", "victim_atk": "500", "victim_max_hp": "30000", "damage": "7000"},
            {"ms": "3000", "kind": "PLAYER_DEAD", "hero": "H_Ally", "instance": "@2", "camp": "1"},
        ]

    def test_explains_benefits_and_zaojun_bond(self):
        result = analyze(self.meta, self.rows)
        self.assertEqual(result["metrics"]["calculator_damage"], 5000)
        self.assertEqual(result["benefits"]["given"][0]["effective_healing"], 1200)
        self.assertEqual(result["benefits"]["received"][0]["effective_healing"], 700)
        self.assertEqual(result["benefits"]["allied_energy_spending"][0]["energy_spent"], 1000)
        bond = result["hero_adapter"]["bond_lifecycle"][0]
        self.assertEqual(bond["recipient_death_seconds"], 3.0)
        self.assertFalse(bond["replacement_observed"])
        formula = result["hero_adapter"]["food_offering_formula"]
        self.assertEqual(formula["status"], "captured_operands")
        self.assertEqual(formula["events"][0]["victim_max_hp"], 30000)

    def test_fixed_point_manifest_descales_values_without_mutating_raw_rows(self):
        meta = dict(self.meta, fixed_point_one=1024)
        rows = [dict(row) for row in self.rows]
        for row in rows:
            for key in ("out", "effective", "spent", "actual", "max_hp", "atk", "victim_max_hp"):
                if key in row:
                    row[key] = str(int(row[key]) * 1024)
        result = analyze(meta, rows)
        self.assertEqual(result["metrics"]["calculator_damage"], 5000)
        self.assertEqual(result["benefits"]["given"][0]["effective_healing"], 1200)
        self.assertEqual(result["benefits"]["allied_energy_spending"][0]["energy_spent"], 1000)
        self.assertEqual(result["hero_adapter"]["food_offering_formula"]["events"][0]["victim_max_hp"], 30000)
        self.assertEqual(next(row["out"] for row in rows if row["kind"] == "DAMAGE"), str(5000 * 1024))

    def test_flags_cast_without_completion_or_hit(self):
        rows = self.rows + [
            {"ms": "5000", "kind": "ENERGY_CHANGE", "hero": "H_ZaoJun", "instance": "@1", "camp": "1", "reason": "ultimate_clear", "spent": "1000", "gained": "0"},
            {"ms": "5000", "kind": "PLAYER_SKILL", "phase": "start", "hero": "H_ZaoJun", "instance": "@1", "camp": "1", "skill": "skill2", "state": "skill"},
            {"ms": "5200", "kind": "BUFF_ADD", "id": "control", "src": "H_Enemy", "src_instance": "@9", "dst": "H_ZaoJun", "dst_instance": "@1", "buff_state": "type:Stun"},
            {"ms": "5500", "kind": "PLAYER_DEAD", "hero": "H_ZaoJun", "instance": "@1", "camp": "1"},
        ]
        result = analyze(self.meta, rows)
        text = " ".join(item["finding"] for item in result["findings"])
        self.assertIn("No completion callback", text)
        self.assertIn("no directly attributed hit", text)

    def test_missing_end_callback_does_not_imply_interruption_when_hits_exist(self):
        rows = [row for row in self.rows if not (
            row.get("kind") == "PLAYER_SKILL" and row.get("phase") == "end"
        )]
        result = analyze(self.meta, rows)
        finding = next(item for item in result["findings"] if "No completion callback" in item["finding"])
        self.assertIn("still produced 1 attributed hit", finding["reason"])
        self.assertIn("does not establish cancellation or interruption", finding["reason"])
        self.assertNotIn("incomplete cast", finding["reason"])

    def test_clock_reset_is_detected_in_recorded_order(self):
        reset = "Battle-clock reset detected"
        self.assertFalse(any(reset in w for w in analyze(self.meta, self.rows)["coverage_warnings"]))
        rows = self.rows + [{"ms": "200", "kind": "DAMAGE", "src": "H_Enemy", "src_instance": "@9", "src_camp": "2",
                             "dst": "H_ZaoJun", "dst_instance": "@1", "dst_camp": "1", "out": "10"}]
        self.assertTrue(any(reset in w for w in analyze(self.meta, rows)["coverage_warnings"]))

    def test_symbolic_runtime_alias_is_not_reported_as_second_instance(self):
        rows = self.rows + [
            {"ms": "50", "kind": "FEATURE_ENTER", "hero": "H_ZaoJun", "instance": "?", "camp": "1", "feature": "H_ZaoJun_skill0_Model", "method": "tick"},
        ]
        result = analyze(self.meta, rows)
        self.assertEqual(result["target_instances"], ["@1"])
        self.assertEqual(result["target_match_aliases"], ["H_ZaoJun"])
        self.assertFalse(any("Selected target resolved" in warning for warning in result["coverage_warnings"]))

    def test_ultimate_cycle_prefers_post_transfer_resource_snapshot(self):
        rows = self.rows + [
            {"ms": "1000", "kind": "TARGET_SELECTION", "hero": "H_ZaoJun", "instance": "@1", "camp": "1", "feature": "H_ZaoJun_skill3_Model", "targets": "@9"},
            {"ms": "1000", "kind": "FEATURE_EXIT", "hero": "H_ZaoJun", "instance": "@1", "camp": "1", "feature": "H_ZaoJun_skill3_Model", "self_state": "energyCount:204000,cachedEnergyCount:0,energyMaxCount:1228800"},
            {"ms": "1000", "kind": "FEATURE_EXIT", "hero": "H_ZaoJun", "instance": "@1", "camp": "1", "feature": "H_ZaoJun_skill3_Model", "self_state": "energyCount:0,cachedEnergyCount:204000,energyMaxCount:1228800"},
        ]
        result = analyze(self.meta, rows)
        cycle = result["hero_adapter"]["ultimate_cycles"][0]
        self.assertEqual(cycle["stored_at_start"], 0)
        self.assertEqual(cycle["committed_at_start"], 199.21875)

    def test_summons_and_forms_count_toward_the_hero(self):
        rows = self.rows + [
            {"ms": "2100", "kind": "DAMAGE", "src": "H_ZaoJun_Clone", "src_instance": "@1-0", "src_master": "H_ZaoJun#@1", "src_camp": "1", "dst": "H_Enemy", "dst_instance": "@9", "dst_camp": "2", "out": "3000"},
            {"ms": "2200", "kind": "DAMAGE", "src": "H_Ally", "src_instance": "@2", "src_master": "nil", "src_camp": "1", "dst": "H_Enemy", "dst_instance": "@9", "dst_camp": "2", "out": "2000"},
            {"ms": "2100", "kind": "HIT_APPLIED", "src": "H_ZaoJun_Clone", "src_instance": "@1-0", "src_master": "H_ZaoJun#@1", "src_camp": "1", "dst": "H_Enemy", "dst_instance": "@9", "dst_camp": "2", "hp_lost": "2500"},
            {"ms": "2200", "kind": "HIT_APPLIED", "src": "H_Ally", "src_instance": "@2", "src_master": "nil", "src_camp": "1", "dst": "H_Enemy", "dst_instance": "@9", "dst_camp": "2", "hp_lost": "500"},
        ]
        metrics = analyze(self.meta, rows)["metrics"]
        self.assertEqual(metrics["calculator_damage"], 5000)
        self.assertEqual(metrics["hero_damage_with_summons"], 8000)
        self.assertAlmostEqual(metrics["hero_team_share_with_summons"], 0.8)
        self.assertEqual(metrics["summon_damage"], {"H_ZaoJun_Clone": 3000})
        self.assertEqual(metrics["enemy_hp_lost"], 3000)
        self.assertAlmostEqual(metrics["hero_hp_share_with_summons"], 2500 / 3000)

    def test_level_suppression_uses_mode_and_level_gap(self):
        with tempfile.TemporaryDirectory() as temp:
            battle = Path(temp) / "battle"
            battle.mkdir()
            (battle / "battle_mode.json").write_text(json.dumps({"2": {"id": 2, "lv_pressing": 1}, "64": {"id": 64, "lv_pressing": 0}}))
            (battle / "lv_pressing.json").write_text(json.dumps({
                "__m": {},
                "1": {"id": 1, "reduce_damage_fix": 0, "increase_damage_fix": 0, "increase_antiCtrlRotio_fix": 0, "real_reduce_damage_fix": 0},
                "30": {"id": 30, "reduce_damage_fix": 102.4, "increase_damage_fix": 51.2, "increase_antiCtrlRotio_fix": 51.2, "real_reduce_damage_fix": 20.48},
                "40": {"id": 40, "reduce_damage_fix": 204.8, "increase_damage_fix": 102.4, "increase_antiCtrlRotio_fix": 102.4, "real_reduce_damage_fix": 61.44},
            }))
            rows = [dict(row) for row in self.rows]
            for row in rows:
                if row["kind"] == "PLAYER_LINEUP":
                    row["level"] = "100" if row["camp"] == "1" else "150"
            meta = dict(self.meta, fixed_point_one=1024, battle={"mode": "2"})
            pressing = analyze(meta, rows, config_root=temp)["level_suppression"]
            self.assertTrue(pressing["active"])
            self.assertEqual((pressing["own_level"], pressing["enemy_level"], pressing["gap"]), (100, 150, 50))
            # A gap above the table maximum uses the highest configured row.
            self.assertAlmostEqual(pressing["own_damage_multiplier"], 0.8)
            self.assertAlmostEqual(pressing["enemy_damage_multiplier"], 1.1)
            boss = analyze(dict(meta, battle={"mode": "64"}), rows, config_root=temp)["level_suppression"]
            self.assertFalse(boss["active"])
            self.assertEqual(boss["own_damage_multiplier"], 1.0)

    def test_rebuild_and_compare_write_reports(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            folders = []
            for index, variant in enumerate(("single-target", "five-target"), 1):
                folder = root / variant
                folder.mkdir()
                meta = json.loads(json.dumps(self.meta))
                meta["experiment"]["variant"] = variant
                (folder / "capture_manifest.json").write_text(json.dumps(meta), encoding="utf-8")
                (folder / "events.jsonl").write_text("\n".join(json.dumps(row) for row in self.rows), encoding="utf-8")
                rebuild(folder)
                self.assertTrue((folder / "HERO_GUIDE.md").exists())
                folders.append(folder)
            output = root / "comparison"
            compare(folders, output)
            self.assertTrue((output / "COMPARISON.md").exists())


class HeroReportTests(unittest.TestCase):
    def report(self, *fights):
        from combat_analysis import hero_report
        with tempfile.TemporaryDirectory() as temp:
            folders = []
            for index, rows in enumerate(fights, 1):
                folder = Path(temp) / f"{index:02d}_stage_1"
                folder.mkdir()
                (folder / "capture_manifest.json").write_text(json.dumps(
                    {"capture_id": f"f{index}", "battle": {"param": "1", "result": "victory"}}))
                (folder / "events.jsonl").write_text("\n".join(json.dumps(row) for row in rows))
                folders.append(folder)
            return hero_report(folders, "H_ZaoJun")

    def test_fight_without_own_cast_is_still_reported(self):
        text = self.report([
            {"ms": "0", "kind": "COMBATANT_SNAPSHOT", "hero": "H_ZaoJun", "instance": "@1", "camp": "1"},
            {"ms": "500", "kind": "PLAYER_DEAD", "hero": "H_ZaoJun", "instance": "@1", "camp": "1"},
            {"ms": "900", "kind": "BATTLE_END"},
        ])
        self.assertIn("1 fight(s)", text)
        self.assertIn("| 0.5 |", text)

    def test_survival_and_energy_need_complete_observation(self):
        cast = {"ms": "100", "kind": "PLAYER_SKILL", "phase": "start", "hero": "H_ZaoJun",
                "instance": "@1", "camp": "1", "skill": "401414"}
        energy = {"ms": "200", "kind": "ENERGY_CHANGE", "hero": "H_ZaoJun", "instance": "@1",
                  "camp": "1", "after": "300", "gained": "300", "reason": "1"}
        complete = self.report([cast, energy, {"ms": "900", "kind": "BATTLE_END"}])
        self.assertIn("survived", complete)
        self.assertIn("never", complete)
        partial = self.report([cast])
        self.assertNotIn("survived", partial)
        self.assertIn("no death recorded", partial)
        self.assertNotIn("never", partial)


    def test_skill_label_names_skill_ids_but_not_buff_ids(self):
        from combat_analysis import skill_label
        self.assertEqual(skill_label("401424"), "Ferry the Dead (401424)")
        self.assertEqual(skill_label("40142101"), "40142101")
        self.assertEqual(skill_label("normal_or_delayed"), "normal_or_delayed")

    def test_back_to_back_casts_merge_into_one_channel(self):
        from combat_analysis import _cast_chains
        casts = [{"skill": "401414", "start": 1000, "end": 5000}, {"skill": "401414", "start": 5000, "end": 9000},
                 {"skill": "401451", "start": 9500, "end": 9900}, {"skill": "401414", "start": 12000, "end": 13000}]
        chains = _cast_chains(casts)
        self.assertEqual([(c["skill"], c["start"], c["end"], c["casts"]) for c in chains],
                         [("401414", 1000, 9000, 2), ("401451", 9500, 9900, 1), ("401414", 12000, 13000, 1)])


class ProbeTests(unittest.TestCase):
    def test_probe_dumps_the_fight_input_for_lineup_units(self):
        probe = lua_probe("H_HaiKuiTe", "/sdcard/probe.log")
        self.assertIn("emit('HERO_INPUT'", probe)
        self.assertIn("curRoundData", probe)
        self.assertIn("team.totem", probe)
        self.assertIn("team_member", probe)
        self.assertNotIn("%TARGET%", probe)


class CaptureContextTests(unittest.TestCase):
    DUMPSYS = "  Packages:\n    versionCode=238 minSdk=21 targetSdk=34\n    versionName=2.3.8\n"

    def experiment(self, **changes):
        return dict({"client_build": "", "automation": "unknown"}, **changes)

    def profile(self, body):
        from hero_combat_capture import load_profile
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        path = Path(temp.name) / "profile.json"
        path.write_text(json.dumps(body))
        return load_profile(path)

    def test_build_is_parsed_from_dumpsys(self):
        from hero_combat_capture import parse_client_build
        self.assertEqual(parse_client_build(self.DUMPSYS), "2.3.8 (238)")
        self.assertIsNone(parse_client_build("Unable to find package"))

    def test_cli_build_wins_and_detected_build_fills_the_gap(self):
        from hero_combat_capture import capture_context
        experiment, _ = capture_context(self.experiment(client_build="manual"), "zeus", None, "2.3.8 (238)")
        self.assertEqual((experiment["client_build"], experiment["client_build_source"]), ("manual", "cli"))
        experiment, gaps = capture_context(self.experiment(), "zeus", None, "2.3.8 (238)")
        self.assertEqual((experiment["client_build"], experiment["client_build_source"]), ("2.3.8 (238)", "adb"))
        self.assertNotIn("client_build", gaps)
        experiment, gaps = capture_context(self.experiment(), "zeus", None, None)
        self.assertIsNone(experiment["client_build_source"])
        self.assertIn("client_build", gaps)

    def test_profile_is_copied_with_digest_and_supplies_automation(self):
        from hero_combat_capture import capture_context
        profile = self.profile({"account": {"automation": "auto"},
                                "heroes": {"heket": {"relic": {"name": "R", "level": 3}}}})
        self.assertEqual(len(profile["sha256"]), 64)
        experiment, gaps = capture_context(self.experiment(), "heket", profile, "b")
        self.assertEqual(experiment["profile"]["body"]["heroes"]["heket"]["relic"]["level"], 3)
        self.assertEqual((experiment["automation"], experiment["automation_source"]), ("auto", "profile"))
        self.assertEqual(gaps, [])

    def test_missing_context_is_listed_as_gaps(self):
        from hero_combat_capture import capture_context
        _, gaps = capture_context(self.experiment(), "heket", None, None)
        self.assertEqual(gaps, ["client_build", "profile", "automation", "heroes.heket.relic"])
        profile = self.profile({"account": {"automation": None}, "heroes": {"heket": {"relic": None}}})
        _, gaps = capture_context(self.experiment(automation="manual"), "heket", profile, "b")
        self.assertEqual(gaps, ["heroes.heket.relic"])

    def test_missing_profile_file_is_none_and_broken_profile_fails(self):
        from hero_combat_capture import load_profile
        self.assertIsNone(load_profile(Path("/nonexistent/profile.json")))
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "profile.json"
            path.write_text("{broken")
            with self.assertRaises(ValueError):
                load_profile(path)


class FightSplitterTests(unittest.TestCase):
    def test_session_writes_one_folder_per_fought_scene(self):
        meta = {"capture_id": "session_x", "fixed_point_one": 1024,
                "hero": {"id": 4013, "slug": "zaojun", "runtime_identity": "H_ZaoJun"},
                "experiment": {"name": "", "variant": "single", "repeat": 1}}
        def scene(name, kind, **extra):
            return {"kind": kind, "scene": name, "mode": "1", "param": "5042", "seed": "77", "round": "1", **extra}
        rows = [
            {"ms": "0", "kind": "READY"},
            scene("teams", "BATTLE_STATE", state="1", mode="-1"),
            {"ms": "0", "kind": "PLAYER_LINEUP", "hero": "H_ZaoJun", "instance": "@1", "camp": "1"},
            scene("a", "BATTLE_STATE", state="6"),
            {"ms": "100", "kind": "DAMAGE", "src": "H_ZaoJun", "src_instance": "@1", "src_camp": "1", "out": "1024"},
            scene("a", "BATTLE_END", result="1"),
            scene("b", "BATTLE_STATE", state="6", mode="63", param="0"),
            {"ms": "50", "kind": "DAMAGE", "src": "H_ZaoJun", "src_instance": "@1", "src_camp": "1", "out": "2048"},
            scene("c", "BATTLE_STATE", state="6", mode="999", param="7"),
            {"ms": "50", "kind": "DAMAGE", "src": "H_ZaoJun", "src_instance": "@1", "src_camp": "1", "out": "2048"},
        ]
        with tempfile.TemporaryDirectory() as temp:
            splitter = FightSplitter(Path(temp), meta, "1", None)
            for row in rows:
                splitter.feed(row)
            splitter.close()
            folders = sorted(p.name for p in Path(temp).iterdir())
            self.assertEqual(folders, ["01_stage_5042", "02_friend_battle_0", "03_mode999_7"])
            third = json.loads((Path(temp) / folders[2] / "capture_manifest.json").read_text())
            self.assertEqual(third["experiment"]["mode"], "unspecified")
            first = json.loads((Path(temp) / folders[0] / "capture_manifest.json").read_text())
            self.assertEqual(first["battle"]["result"], "victory")
            self.assertEqual(first["battle"]["seed"], "77")
            self.assertEqual(first["experiment"]["mode"], "pve")
            second = json.loads((Path(temp) / folders[1] / "capture_manifest.json").read_text())
            self.assertEqual(second["battle"]["result"], "unknown")
            self.assertEqual(second["experiment"]["mode"], "pvp")
            first_kinds = [json.loads(l)["kind"] for l in (Path(temp) / folders[0] / "events.jsonl").read_text().splitlines()]
            self.assertEqual(first_kinds[0], "READY")
            self.assertIn("PLAYER_LINEUP", first_kinds)


if __name__ == "__main__":
    unittest.main()
