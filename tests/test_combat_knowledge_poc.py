import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from scripts.combat_knowledge.opportunities import CLASSIFIERS
from scripts.combat_knowledge.store import consolidate, export_snapshot, guide, initialize, rule_evidence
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

    def test_context_carries_build_source_development_and_profile(self):
        def snap(hero, instance, fields):
            return {"kind": "COMBATANT_SNAPSHOT", "hero": hero, "instance": instance, "camp": "1",
                    "player_fields": fields}
        rows = [snap("H_ZhouSi", "@z", "level:452,evo:16"), snap("H_ZhouSi", "@z", "level:999,evo:1"),
                snap("H_MaZu", "@m", "level:9223372036854775807,evo:12"),
                dict(snap("H_YaDianNa", "@enemy", "level:1,evo:1"), camp="-1")]
        write_capture(self.root / "session_test/01_stage_5229", "ctx", rows)
        path = self.root / "session_test/01_stage_5229/capture_manifest.json"
        manifest = json.loads(path.read_text())
        manifest["experiment"] = {"client_build": "2.3.8 (238)", "client_build_source": "adb",
                                  "profile": {"sha256": "abc", "body": {"heroes": {"zeus": {"relic": "R"}}}}}
        manifest["context_gaps"] = ["heroes.zeus.relic"]
        path.write_text(json.dumps(manifest))
        context = next(iter_battles([self.root]))["context"]
        self.assertEqual((context["client_build"], context["client_build_source"]), ("2.3.8 (238)", "adb"))
        self.assertEqual(context["development"], {"zeus": {"level": "452", "evo_raw": "16"}, "mazu": None})
        self.assertEqual(context["profile_sha256"], "abc")
        self.assertEqual(context["profile_heroes"], {"zeus": {"relic": "R"}})
        self.assertEqual(context["capture_context_gaps"], ["heroes.zeus.relic"])

    def test_measured_relic_comes_from_the_lineup_probe(self):
        def lineup_row(hero, instance, **relic):
            return dict(lineup(hero, instance), **relic)
        rows = [lineup_row("H_HaiKuiTe", "@h", relic_level="35", relic_tier="4", relic_skill="301264"),
                lineup_row("H_ZhouSi", "@z", relic_level="0", relic_tier="0", relic_skill="none"),
                lineup_row("H_MaZu", "@m", relic_level="nil", relic_tier="?", relic_skill="?"),
                lineup("H_YaDianNa", "@a"),
                lineup_row("H_HaiKuiTe", "@enemy", camp="-1", relic_level="1", relic_tier="1", relic_skill="301261")]
        write_capture(self.root / "session_test/01_stage_5229", "relic-probe", rows)
        context = next(iter_battles([self.root]))["context"]
        self.assertEqual(context["relic"], {
            "heket": {"upgrade": "35", "tier": "4", "skill": "301264"},
            "zeus": {"upgrade": "0", "tier": "0", "skill": "none"},
            "mazu": None, "athena": None})

    def heket_trials(self, tier, summons):
        frog = {"kind": "SUMMON_CREATE", "master": "H_HaiKuiTe", "master_instance": "@h",
                "summon": "H_HaiKuiTe_Frog", "camp": "1", "ms": "1000"}
        rows = [dict(lineup("H_HaiKuiTe", "@h"), relic_level="35", relic_tier=tier, relic_skill="301264")]
        rows += [dict(frog, summon_instance=f"@f{i}") for i in range(summons)]
        self.heket_runs = getattr(self, "heket_runs", 0) + 1
        root = self.root / f"run{self.heket_runs}"
        write_capture(root / "session_test/01_stage_5229", f"tier{tier}", rows)
        return next(iter_battles([root]))["opportunities"]["heket.replacement_at_base_limit.v1"]

    def test_heket_limit_follows_the_measured_relic_tier(self):
        # tier 4 raises the limit to 5: summons with 3 or 4 living frogs are below it
        trials = self.heket_trials("4", 6)
        self.assertEqual([(t["outcome"], t["details"]["living_before"]) for t in trials],
                         [("ineligible", 3), ("ineligible", 4), ("ambiguous", 5)])
        self.assertEqual(trials[2]["reason"], "removed frog not identified")
        self.assertEqual(trials[2]["details"]["active_limit"], 5)
        # tiers 1 to 3 give limit 4, tier 0 keeps the base limit 3
        self.assertEqual([t["outcome"] for t in self.heket_trials("1", 5)], ["ineligible", "ambiguous"])
        self.assertEqual([t["outcome"] for t in self.heket_trials("0", 4)], ["ambiguous"])

    def replacement(self, hps, removed, extra=(), snapshot=True, maxima=None):
        """Five frogs at the tier 4 limit, then a sixth summon that removes frog `removed`."""
        frog = {"kind": "SUMMON_CREATE", "master": "H_HaiKuiTe", "master_instance": "@h",
                "summon": "H_HaiKuiTe_Frog", "camp": "1", "ms": "1000"}
        rows = [dict(lineup("H_HaiKuiTe", "@h"), relic_level="30", relic_tier="4", relic_skill="301264")]
        for index, value in enumerate(hps):
            rows.append(dict(frog, summon_instance=f"@f{index}"))
            if snapshot:
                maximum = (maxima or hps)[index] if maxima else 100
                rows.append({"kind": "COMBATANT_SNAPSHOT", "hero": "H_HaiKuiTe_Frog", "instance": f"@f{index}",
                             "CurHp": str(value), "Hp": str(maximum), "ms": "1000", "camp": "1"})
        rows += list(extra)
        rows.append({"kind": "PLAYER_DEAD", "hero": "H_HaiKuiTe_Frog", "instance": f"@f{removed}",
                     "ms": "5000", "camp": "1"})
        rows.append(dict(frog, summon_instance="@new", ms="5000"))
        self.heket_runs = getattr(self, "heket_runs", 0) + 1
        root = self.root / f"rep{self.heket_runs}"
        write_capture(root / "session_test/01_stage_5229", "replace", rows)
        trials = next(iter_battles([root]))["opportunities"]["heket.replacement_at_base_limit.v1"]
        return trials[-1]

    def test_heket_replacement_of_the_lowest_frog_is_confirmed(self):
        trial = self.replacement([100, 80, 100, 100, 100], removed=1)
        self.assertEqual((trial["outcome"], trial["reason"]), ("confirmed", None))
        self.assertEqual(trial["details"]["lowest"], ["@f1"])

    def test_heket_replacement_of_a_healthier_frog_fails(self):
        trial = self.replacement([100, 80, 100, 100, 100], removed=0)
        self.assertEqual((trial["outcome"], trial["reason"]), ("failed", "a frog with lower HP stayed alive"))

    def test_heket_replacement_with_equal_hp_is_a_tie(self):
        trial = self.replacement([100, 100, 100, 100, 100], removed=2)
        self.assertEqual((trial["outcome"], trial["reason"]),
                         ("ambiguous", "tie at the lowest HP: tie-break not known"))

    def test_heket_replacement_without_known_hp_is_ambiguous(self):
        trial = self.replacement([100, 80, 100, 100, 100], removed=1, snapshot=False)
        self.assertEqual(trial["reason"], "frog HP not known for every living frog")

    def test_heket_hp_change_in_the_same_tick_keeps_the_case_open(self):
        hit = {"kind": "HIT_APPLIED", "dst_instance": "@f3", "before": "100", "after": "60", "ms": "5000"}
        trial = self.replacement([100, 80, 100, 100, 100], removed=1, extra=[hit])
        self.assertEqual(trial["reason"], "HP changed in the same tick: order of events not recorded")

    def test_heket_lethal_damage_in_the_same_tick_is_not_a_replacement(self):
        hit = {"kind": "HIT_APPLIED", "dst_instance": "@f1", "before": "80", "after": "0", "ms": "5000"}
        trial = self.replacement([100, 80, 100, 100, 100], removed=1, extra=[hit])
        self.assertEqual(trial["reason"], "removed frog took lethal damage in the same tick")

    def test_heket_hp_updates_from_earlier_hits_and_heals(self):
        hit = {"kind": "HIT_APPLIED", "dst_instance": "@f4", "before": "100", "after": "30", "ms": "3000"}
        heal = {"kind": "HEAL", "dst_instance": "@f1", "before": "80", "after": "100", "ms": "4000"}
        trial = self.replacement([100, 80, 100, 100, 100], removed=4, extra=[hit, heal])
        self.assertEqual(trial["outcome"], "confirmed")

    def test_heket_absolute_and_ratio_disagreement_keeps_the_case_open(self):
        trial = self.replacement([100, 100, 100, 100, 100], removed=0, maxima=[120, 100, 100, 100, 100])
        self.assertEqual(trial["reason"], "lowest absolute HP and lowest HP ratio disagree")

    def test_hero_input_gives_investment_and_totem(self):
        member = ("{equips:{1:{affix:{},exp:0,id:130301,lrace:0,lv:5,oid:9,race:3},"
                  "2:{affix:{},exp:0,id:130302,lrace:0,lv:4,oid:8,race:3}},"
                  "exclusive_equip_level:30,id:3012,sig:{},throne_equip_level:0}")
        rows = [lineup("H_HaiKuiTe", "@h"),
                {"kind": "COMBATANT_SNAPSHOT", "hero": "H_HaiKuiTe", "instance": "@h", "camp": "1", "ms": "1"},
                {"kind": "HERO_INPUT", "hero": "H_MainPlayer", "camp": "1", "status": "totem",
                 "data": "{level:7,totem_id:1005}"},
                {"kind": "HERO_INPUT", "hero": "team_member", "camp": "1", "status": "found",
                 "instance": "@h", "data": member},
                {"kind": "HERO_INPUT", "hero": "team_member", "camp": "-1", "status": "found",
                 "instance": "@enemy", "data": member}]
        write_capture(self.root / "session_test/01_stage_5229", "input", rows)
        context = next(iter_battles([self.root]))["context"]
        self.assertEqual(context["totem"], {"level": "7", "totem_id": "1005"})
        self.assertEqual(context["hero_input"]["heket"], {
            "artifacts": [{"pos": "1", "id": "130301", "level": "5", "suit": "3"},
                          {"pos": "2", "id": "130302", "level": "4", "suit": "3"}],
            "throne_level": "0", "relic_level": "30", "hero_id": "3012"})

    def test_hero_input_without_a_matching_snapshot_is_left_out(self):
        rows = [lineup("H_HaiKuiTe", "@h"),
                {"kind": "HERO_INPUT", "hero": "team_member", "camp": "1", "status": "found",
                 "instance": "@other", "data": "{id:3012}"}]
        write_capture(self.root / "session_test/01_stage_5229", "input2", rows)
        context = next(iter_battles([self.root]))["context"]
        self.assertEqual(context["hero_input"], {})

    def test_heket_unreadable_tier_leaves_the_limit_unknown(self):
        trial, = self.heket_trials("?", 4)
        self.assertEqual(trial["outcome"], "ambiguous")
        self.assertEqual(trial["reason"], "active frog limit unknown: relic state not captured")

    def test_heket_with_declared_relic_names_the_unreviewed_mapping(self):
        frog = {"kind": "SUMMON_CREATE", "master": "H_HaiKuiTe", "master_instance": "@h",
                "summon": "H_HaiKuiTe_Frog", "camp": "1", "ms": "1000"}
        rows = [lineup("H_HaiKuiTe", "@h")] + [dict(frog, summon_instance=f"@f{i}") for i in range(4)]
        write_capture(self.root / "session_test/01_stage_5229", "relic", rows)
        path = self.root / "session_test/01_stage_5229/capture_manifest.json"
        manifest = json.loads(path.read_text())
        manifest["experiment"] = {"profile": {"sha256": "x", "body": {"heroes": {"heket": {"relic": "R"}}}}}
        path.write_text(json.dumps(manifest))
        trial, = next(iter_battles([self.root]))["opportunities"]["heket.replacement_at_base_limit.v1"]
        self.assertEqual(trial["reason"], "active frog limit unknown: relic-to-limit mapping not reviewed")

    def test_conflicting_capture_id_rejects_changed_events(self):
        for session, hero in (("original", "H_ZhouSi"), ("conflict", "H_KaESi")):
            write_capture(self.root / session / "01_stage_5229", "shared", [lineup(hero, "@1")])
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            list(iter_battles([self.root]))

    def test_every_catalog_rule_has_a_classifier(self):
        catalog = json.loads((ROOT / "scripts/combat_knowledge/rules.json").read_text())
        self.assertEqual(set(catalog["opportunity_rules"]), set(CLASSIFIERS))
        for rule in catalog["opportunity_rules"].values():
            self.assertIn(rule["mechanic"], catalog["templates"])
            self.assertEqual(catalog["bindings"][rule["hero"]][1], rule["mechanic"])

    def test_zeus_hits_are_judged_per_enemy_alive_through_the_window(self):
        cast = {"kind": "PLAYER_SKILL", "hero": "H_ZhouSi", "instance": "@z", "camp": "1",
                "skill": "500514", "phase": "start", "ms": "1000"}
        hit = {"kind": "DAMAGE", "src": "H_ZhouSi", "src_instance": "@z", "src_camp": "1",
               "dst_camp": "-1", "skill": "500514", "out": "5", "ms": "1200"}
        rows = [lineup("H_ZhouSi", "@z"), lineup("M_A", "@a", "-1"), lineup("M_B", "@b", "-1"),
                lineup("M_C", "@c", "-1"), cast,
                dict(hit, dst_instance="@a"), dict(hit, dst_instance="@a"), dict(hit, dst_instance="@a"),
                dict(hit, dst_instance="@b"), dict(hit, dst_instance="@c"),
                {"kind": "PLAYER_DEAD", "hero": "M_C", "instance": "@c", "camp": "-1", "ms": "1300"},
                lineup("M_Late", "@late", "-1"), dict(cast, phase="end", ms="2000"),
                {"kind": "BATTLE_END", "ms": "5000"}]
        write_capture(self.root / "session_test/01_stage_5229", "zeus-hits", rows)
        battle, = iter_battles([self.root])
        trials = battle["opportunities"]["zeus.hits_per_living_enemy.v1"]
        outcomes = {t["details"]["target"]: (t["outcome"], t["details"]["hits"]) for t in trials}
        self.assertEqual(outcomes, {"@a": ("confirmed", 3), "@b": ("failed", 1), "@c": ("ineligible", 1)})
        self.assertEqual({t["details"]["target_hero"] for t in trials}, {"M_A", "M_B", "M_C"})
        self.assertEqual(trials[0]["line"], 5)

    def test_zeus_ignores_dead_enemies_and_non_combatants(self):
        rows = [lineup("H_ZhouSi", "@z"), lineup("M_A", "@a", "-1"),
                {"kind": "PLAYER_DEAD", "hero": "M_A", "instance": "@a", "camp": "-1"},
                {"kind": "BUFF_REMOVE", "dst": "M_A", "dst_instance": "@a", "id": "1"},
                {"kind": "COMBATANT_SNAPSHOT", "hero": "H_MainPlayer", "instance": "defender_main_player",
                 "camp": "-1"},
                {"kind": "PLAYER_SKILL", "hero": "H_ZhouSi", "instance": "@z", "camp": "1",
                 "skill": "500514", "phase": "start"},
                {"kind": "BATTLE_END"}]
        write_capture(self.root / "session_test/01_stage_5229", "zeus-dead", rows)
        battle, = iter_battles([self.root])
        self.assertEqual(battle["opportunities"]["zeus.hits_per_living_enemy.v1"], [])

    def test_zeus_summoned_enemies_are_ambiguous_before_outcome(self):
        rows = [lineup("H_ZhouSi", "@z"),
                {"kind": "COMBATANT_SNAPSHOT", "hero": "M_Totem", "instance": "@t", "camp": "-1",
                 "master": "M_Caster"},
                {"kind": "PLAYER_SKILL", "hero": "H_ZhouSi", "instance": "@z", "camp": "1",
                 "skill": "500514", "phase": "start"},
                {"kind": "BATTLE_END"}]
        write_capture(self.root / "session_test/01_stage_5229", "zeus-summon", rows)
        battle, = iter_battles([self.root])
        trial, = battle["opportunities"]["zeus.hits_per_living_enemy.v1"]
        self.assertEqual((trial["outcome"], trial["details"]["hits"]), ("ambiguous", 0))
        self.assertIn("summoned", trial["reason"])

    def test_zeus_window_without_battle_end_is_unobservable(self):
        rows = [lineup("H_ZhouSi", "@z"), lineup("M_A", "@a", "-1"),
                {"kind": "PLAYER_SKILL", "hero": "H_ZhouSi", "instance": "@z", "camp": "1",
                 "skill": "500514", "phase": "start"}]
        write_capture(self.root / "session_test/01_stage_5229", "zeus-open", rows)
        battle, = iter_battles([self.root])
        trial, = battle["opportunities"]["zeus.hits_per_living_enemy.v1"]
        self.assertEqual(trial["outcome"], "unobservable")

    def test_heqet_at_base_limit_stays_ambiguous_without_relic_state(self):
        frog = {"kind": "SUMMON_CREATE", "master": "H_HaiKuiTe", "master_instance": "@h",
                "summon": "H_HaiKuiTe_Frog", "camp": "1", "ms": "4000"}
        rows = [lineup("H_HaiKuiTe", "@h")]
        rows += [dict(frog, summon_instance=f"@f{i}", ms="1000") for i in range(3)]
        rows += [{"kind": "PLAYER_DEAD", "hero": "H_HaiKuiTe_Frog", "instance": "@f1", "camp": "1", "ms": "4000"},
                 dict(frog, summon_instance="@f3")]
        write_capture(self.root / "session_test/01_stage_5229", "frogs", rows)
        battle, = iter_battles([self.root])
        trial, = battle["opportunities"]["heket.replacement_at_base_limit.v1"]
        self.assertEqual(trial["outcome"], "ambiguous")
        self.assertIn("relic", trial["reason"])
        self.assertEqual(trial["details"]["removed_same_tick"], ["@f1"])
        self.assertEqual(trial["details"]["living_before"], 3)

    def test_athena_recipients_without_aura_radius_are_ambiguous(self):
        cast = {"kind": "PLAYER_SKILL", "hero": "H_YaDianNa", "instance": "@a", "camp": "1",
                "skill": "200624", "phase": "start", "ms": "2000"}
        shield = {"kind": "BUFF_ADD", "src": "H_YaDianNa", "src_instance": "@a", "dst_instance": "@a",
                  "id": "20062401", "via": "data", "ms": "2000"}
        rows = [lineup("H_YaDianNa", "@a"), lineup("H_Ally", "@b"), lineup("M_X", "@x", "-1"),
                cast, shield, dict(cast, phase="end", ms="2500"), dict(cast, ms="9000")]
        write_capture(self.root / "session_test/01_stage_5229", "aura", rows)
        battle, = iter_battles([self.root])
        trials = battle["opportunities"]["athena.first_cast_shield_targets.v1"]
        self.assertEqual({t["details"]["candidate"]: t["details"]["received_shield"] for t in trials},
                         {"@a": True, "@b": False})
        self.assertEqual({t["outcome"] for t in trials}, {"ambiguous"})

    def test_chaos_multiplier_needs_same_tick_attack_snapshot(self):
        def cast(ms):
            return {"kind": "PLAYER_SKILL", "hero": "H_KaESi", "instance": "@c", "camp": "1",
                    "skill": "501214", "phase": "start", "ms": str(ms)}

        def snap(ms, atk):
            return {"kind": "COMBATANT_SNAPSHOT", "hero": "H_KaESi", "instance": "@c", "camp": "1",
                    "CurAtk": str(atk), "ms": str(ms)}

        def hit(ms, power):
            return {"kind": "DAMAGE", "src": "H_KaESi", "src_instance": "@c", "src_camp": "1",
                    "dst_camp": "-1", "skill": "501214", "power": str(power), "ms": str(ms)}

        rows = [lineup("H_KaESi", "@c")]
        for ordinal in range(1, 5):
            rows += [snap(ordinal * 100, 10), cast(ordinal * 100), hit(ordinal * 100 + 1, 70)]
        rows += [snap(500, 10), cast(500), hit(501, 90),   # rises -> confirmed
                 snap(600, 10), cast(600), hit(601, 90),   # equal -> failed
                 cast(700), hit(701, 200)]                  # no snapshot -> unobservable
        write_capture(self.root / "session_test/01_stage_5229", "chaos-steps", rows)
        battle, = iter_battles([self.root])
        trials = battle["opportunities"]["chaos.post_expansion_multiplier_rise.v1"]
        self.assertEqual([t["outcome"] for t in trials],
                         ["ineligible"] * 4 + ["confirmed", "failed", "unobservable"])
        self.assertEqual(trials[4]["details"]["multiplier"], 9.0)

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


RULE = "mazu.injured_callback_hp_rise.v1"


def battle(capture_id, outcomes, mode="stage", stage="5229", seed="1", build=None, source=None, details=None):
    trials = [{"file": f"s/{capture_id}/events.jsonl", "line": i, "seq": str(i), "ms": 0,
               "outcome": outcome, "reason": None, "details": dict(details or {})}
              for i, outcome in enumerate(outcomes, 1)]
    return {"capture_id": capture_id, "source_sha256": source or "sha-" + capture_id,
            "context": {"mode": mode, "stage": stage, "seed": seed, "client_build": build,
                        "investment": None, "recorded_lineup_rows": [],
                        "development": {"mazu": {"level": "452", "evo_raw": "16"}}},
            "observations": {}, "opportunities": {RULE: trials}}


def report(*battles):
    return {"schema_version": 2, "battles": list(battles)}


class RuleEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        initialize(self.db)

    def evidence(self):
        return rule_evidence(self.db, RULE)

    def test_repeated_events_in_one_battle_count_as_one_battle(self):
        consolidate(self.db, report(battle("a", ["confirmed"] * 5), battle("b", ["confirmed"], seed="2")))
        evidence = self.evidence()
        self.assertEqual(evidence["evidence"]["eligible"], 6)
        self.assertEqual(evidence["evidence"]["confirmed"], 6)
        self.assertEqual(evidence["evidence"]["independent_battles"], 2)
        self.assertEqual(evidence["status"], "observed")

    def test_same_mode_stage_and_seed_is_not_independent(self):
        consolidate(self.db, report(battle("a", ["confirmed"]), battle("copy", ["confirmed"])))
        self.assertEqual(self.evidence()["evidence"]["independent_battles"], 1)

    def test_unknown_context_dimensions_add_no_diversity(self):
        consolidate(self.db, report(battle("a", ["confirmed"]), battle("b", ["confirmed"], seed="2"),
                                    battle("c", ["confirmed"], mode="tower", seed="3")))
        evidence = self.evidence()
        self.assertEqual(evidence["coverage"]["mode"], {"stage": 2, "tower": 1})
        self.assertEqual(evidence["coverage"]["client_build"], {"unknown": 3})
        self.assertEqual(evidence["evidence"]["distinct_known_contexts"], 0)

    def test_failed_opportunity_is_kept_as_counterexample(self):
        consolidate(self.db, report(battle("a", ["confirmed", "failed", "unobservable", "ineligible"])))
        evidence = self.evidence()
        self.assertEqual(evidence["status"], "contradicted")
        self.assertEqual(evidence["evidence"]["eligible"], 3)
        self.assertEqual(evidence["evidence"]["ineligible"], 1)
        self.assertEqual([c["ref"] for c in evidence["counterexamples"]], ["s/a/events.jsonl:2"])

    def test_missing_outcomes_do_not_refute_or_support(self):
        consolidate(self.db, report(battle("a", ["unobservable", "ambiguous", "ineligible"])))
        evidence = self.evidence()
        self.assertEqual(evidence["status"], "unknown")
        self.assertEqual(evidence["evidence"]["independent_battles"], 0)
        self.assertEqual(evidence["counterexamples"], [])

    def test_reimport_keeps_evidence_and_reanalysis_replaces_battle(self):
        consolidate(self.db, report(battle("a", ["confirmed"])))
        first = self.evidence()
        consolidate(self.db, report(battle("a", ["confirmed"])))
        self.assertEqual(self.evidence(), first)
        consolidate(self.db, report(battle("a", ["failed"])))
        self.assertEqual(self.evidence()["evidence"]["confirmed"], 0)
        self.assertEqual(self.evidence()["evidence"]["failed"], 1)
        history = self.db.execute("SELECT COUNT(*) FROM revision WHERE claim=?", (RULE,)).fetchone()[0]
        self.assertEqual(history, 2)

    def test_changed_source_under_same_capture_id_is_rejected(self):
        consolidate(self.db, report(battle("a", ["confirmed"])))
        with self.assertRaisesRegex(ValueError, "Conflicting"):
            consolidate(self.db, report(battle("a", ["confirmed"], source="other")))

    def test_guide_states_rule_denominator_and_counterexamples(self):
        consolidate(self.db, report(battle("a", ["confirmed", "failed", "ambiguous"])))
        text = guide(self.db, "mazu")
        self.assertIn(f"Prüfregel {RULE} (contradicted)", text)
        self.assertIn("2 berechtigte Fälle in 1 unabhängigen Kämpfen", text)
        self.assertIn("1 Gegenbeispiele", text)
        self.assertIn("1 unklar", text)
        self.assertIn("Begründung: at least one eligible opportunity contradicts", text)

    def test_rule_claim_depends_on_skill_source(self):
        consolidate(self.db, report(battle("a", ["confirmed"])))
        self.assertEqual(self.evidence()["depends_on"][0]["claim_id"], "mazu.skill_1")


class SnapshotTests(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        initialize(self.db)
        consolidate(self.db, report(battle("a", ["confirmed", "failed"]), battle("b", ["confirmed"], seed="2")))

    def test_rule_claim_exports_status_counts_and_limitations_only(self):
        claim = export_snapshot(self.db)["claims"][RULE]
        stored = rule_evidence(self.db, RULE)
        self.assertEqual(claim["type"], "rule")
        self.assertEqual(claim["status"], stored["status"])
        for key in ("eligible", "confirmed", "failed", "independent_battles"):
            self.assertEqual(claim["evidence"][key], stored["evidence"][key])
        self.assertEqual(claim["limitations"], stored["limitations"])
        # per-fight references and counterexample details stay in the store
        self.assertNotIn("counterexamples", claim)
        self.assertNotIn("events.jsonl", json.dumps(claim))

    def test_rule_claim_carries_summary_mechanic_and_mode_coverage(self):
        claim = export_snapshot(self.db)["claims"][RULE]
        self.assertTrue(claim["summary"])
        self.assertTrue(claim["mechanic"])
        self.assertEqual(claim["coverage"]["mode"], {"stage": 2})
        self.assertNotIn("events.jsonl", json.dumps(claim))

    def test_declared_skill_claim_is_bound_to_its_revision(self):
        claims = export_snapshot(self.db)["claims"]
        declared = [key for key, value in claims.items() if value["type"] == "declared"]
        self.assertTrue(declared)
        for key in declared:
            claim, _, version = key.partition("@")
            self.assertRegex(version, r"^[0-9a-f]{12}$")
            self.assertEqual(claims[key]["status"], "declared")


class StatusTests(unittest.TestCase):
    """Status follows coverage and scope rules, never an event-count threshold."""

    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        initialize(self.db)

    def status(self, *battles):
        consolidate(self.db, report(*battles))
        return rule_evidence(self.db, RULE)

    def test_unknown_scope_dimension_blocks_supported(self):
        claim = self.status(battle("a", ["confirmed"]), battle("b", ["confirmed"], mode="tower", seed="2"))
        self.assertEqual(claim["status"], "observed")
        self.assertTrue(any("client_build" in reason for reason in claim["status_reasons"]))

    def test_repeated_confirmation_across_covered_contexts_is_supported(self):
        claim = self.status(battle("a", ["confirmed"], build="2.3.8"),
                            battle("b", ["confirmed"], mode="tower", seed="2", build="2.3.8"))
        self.assertEqual(claim["status"], "supported")
        self.assertEqual(claim["scope"]["client_build"], ["2.3.8"])

    def test_many_events_in_one_context_stay_observed(self):
        claim = self.status(*[battle(str(i), ["confirmed"] * 50, seed=str(i), build="2.3.8") for i in range(5)])
        self.assertEqual(claim["status"], "observed")
        self.assertTrue(any("mode" in reason for reason in claim["status_reasons"]))

    def test_one_independent_battle_stays_observed(self):
        claim = self.status(battle("a", ["confirmed"], build="2.3.8"),
                            battle("copy", ["confirmed"], mode="stage", build="2.3.8"))
        self.assertEqual(claim["status"], "observed")

    def test_validated_is_never_assigned_automatically(self):
        battles = [battle(str(i), ["confirmed"], mode=mode, seed=str(i), build="2.3.8")
                   for i, mode in enumerate(["stage", "tower", "alliance_boss", "friend_battle"])]
        self.assertEqual(self.status(*battles)["status"], "supported")

    def test_contradiction_names_values_seen_only_in_failures(self):
        claim = self.status(
            battle("a", ["confirmed"], details={"target_hero": "M_A"}),
            battle("b", ["confirmed"], mode="tower", seed="2", details={"target_hero": "M_A"}),
            battle("c", ["failed", "failed"], mode="tower", seed="3", details={"target_hero": "M_B"}))
        self.assertEqual(claim["status"], "contradicted")
        separating = claim["contradiction"]["failure_only_values"]
        self.assertNotIn("mode", separating)
        self.assertEqual(separating["target_hero"], ["M_B"])
        self.assertEqual(claim["contradiction"]["confirmations"], 2)
        self.assertEqual(claim["contradiction"]["failures"], 2)
        self.assertIn("hypothesis", claim["contradiction"]["note"])

    def test_development_of_the_rule_hero_is_a_scope_dimension(self):
        def staged(capture_id, mode, seed, development):
            item = battle(capture_id, ["confirmed"], mode=mode, seed=seed, build="2.3.8")
            item["context"]["development"] = {"mazu": development}
            return item
        known = {"level": "452", "evo_raw": "16"}
        claim = self.status(staged("a", "stage", "1", known), staged("b", "tower", "2", known))
        self.assertEqual(claim["status"], "supported")
        self.assertEqual(claim["scope"]["hero_development"], ['{"evo_raw":"16","level":"452"}'])
        self.db.execute("DELETE FROM battle")
        claim = self.status(staged("c", "stage", "3", known), staged("d", "tower", "4", None))
        self.assertEqual(claim["status"], "observed")
        self.assertIn("hero_development unknown in 1 of 2 decided battles", claim["status_reasons"])

    def test_measured_relic_takes_precedence_over_the_profile(self):
        from scripts.combat_knowledge.store import dimension_value
        rule = {"hero": "heket"}
        measured = {"upgrade": "35", "tier": "4", "skill": "301264"}
        context = {"relic": {"heket": measured}, "profile_heroes": {"heket": {"relic": "profile text"}}}
        self.assertEqual(dimension_value(context, rule, "hero_relic"), '{"skill":"301264","tier":"4","upgrade":"35"}')
        context["relic"] = {"heket": None}
        self.assertEqual(dimension_value(context, rule, "hero_relic"), "profile text")
        self.assertIsNone(dimension_value({"relic": {}}, rule, "hero_relic"))

    def test_changed_skill_text_marks_rule_outdated_and_keeps_evidence(self):
        catalog = json.loads((ROOT / "scripts/combat_knowledge/rules.json").read_text())
        catalog["declared_mechanics"]["mazu"]["source_digest"] = "reviewed-before-text-change"
        consolidate(self.db, report(battle("a", ["confirmed"])), catalog=catalog)
        claim = rule_evidence(self.db, RULE)
        self.assertEqual(claim["status"], "outdated")
        self.assertEqual(claim["status_before_review"], "observed")
        self.assertEqual(claim["evidence"]["confirmed"], 1)


class HealTargetTests(unittest.TestCase):
    """Dionysus and Hephaestus heal the ally with the lowest HP; Caishen's ingot heals below half HP."""

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.runs = 0

    def snapshot(self, instance, current, maximum=100, camp="1", hero="M_Ally"):
        return {"kind": "COMBATANT_SNAPSHOT", "hero": hero, "instance": instance, "camp": camp,
                "CurHp": str(current), "Hp": str(maximum), "ms": "500"}

    def heal(self, hps, target, maxima=None, extra=(), rule="dionysus.heal_target_lowest_hp_ratio.v1"):
        """Healer @d plus allies @a0.. with the given HP; the healer heals ally index `target`."""
        hero, skill = ("H_DiAoNiSuoSi", "500324") if rule.startswith("dionysus") else ("H_HeHuaiSiTuoSi", "401134")
        rows = [lineup(hero, "@d"), dict(self.snapshot("@d", 100, hero=hero))]
        for index, value in enumerate(hps):
            rows += [lineup("M_Ally", f"@a{index}"),
                     self.snapshot(f"@a{index}", value, (maxima or [100] * len(hps))[index])]
        rows += [lineup("M_Enemy", "@e", "-1"), self.snapshot("@e", 1, camp="-1", hero="M_Enemy")]
        rows += list(extra)
        rows.append({"kind": "HEAL", "src": hero, "src_instance": "@d", "src_camp": "1", "dst_camp": "1",
                     "dst_instance": f"@a{target}", "skill": skill, "before": str(hps[target]),
                     "after": str(hps[target] + 10), "max_hp": "100", "ms": "5000"})
        self.runs += 1
        root = self.root / f"run{self.runs}"
        write_capture(root / "session_test/01_stage_5229", "heal", rows)
        return next(iter_battles([root]))["opportunities"][rule][-1]

    def test_heal_of_the_lowest_ally_is_confirmed(self):
        trial = self.heal([90, 40, 80], target=1)
        self.assertEqual((trial["outcome"], trial["reason"]), ("confirmed", None))

    def test_heal_of_a_healthier_ally_fails(self):
        trial = self.heal([90, 40, 80], target=0)
        self.assertEqual((trial["outcome"], trial["reason"]),
                         ("failed", "an ally with a lower HP share stayed alive"))

    def test_equal_lowest_share_is_a_tie(self):
        trial = self.heal([40, 40, 80], target=0)
        self.assertEqual((trial["outcome"], trial["reason"]), ("ambiguous", "tie at the lowest HP share: tie-break not known"))

    def test_lowest_share_without_lowest_absolute_hp_is_confirmed_and_recorded(self):
        # ally 1: 40 of 400 (10 percent) is the lowest share; ally 0 has the lowest absolute HP (30)
        trial = self.heal([30, 40, 80], target=1, maxima=[100, 400, 100])
        self.assertEqual((trial["outcome"], trial["reason"]), ("confirmed", None))
        self.assertFalse(trial["details"]["lowest_absolute_hp"])

    def test_lowest_absolute_hp_without_lowest_share_fails(self):
        trial = self.heal([30, 40, 80], target=0, maxima=[100, 400, 100])
        self.assertEqual(trial["outcome"], "failed")

    def test_lowest_by_both_readings_is_recorded(self):
        self.assertTrue(self.heal([90, 40, 80], target=1)["details"]["lowest_absolute_hp"])

    def test_unknown_hp_keeps_the_case_open(self):
        rows_without = [lineup("M_Ally", "@u")]
        trial = self.heal([90, 40, 80], target=1, extra=rows_without)
        self.assertEqual((trial["outcome"], trial["reason"]), ("ambiguous", "HP not known for every living ally"))

    def test_enemies_are_never_candidates(self):
        trial = self.heal([90, 40, 80], target=1)
        self.assertNotIn("@e", trial["details"]["hp"])

    def test_summoned_ally_with_lower_hp_leaves_the_case_open(self):
        summon = {"kind": "SUMMON_CREATE", "master": "H_DiAoNiSuoSi", "master_instance": "@d", "summon": "M_Echo",
                  "summon_instance": "@s", "camp": "1", "ms": "400"}
        trial = self.heal([90, 40, 80], target=1, extra=[summon, self.snapshot("@s", 10, hero="M_Echo")])
        self.assertEqual((trial["outcome"], trial["reason"]),
                         ("ambiguous", "summoned allies: whether they count as allies is open"))

    def test_caster_with_lower_hp_than_the_target_leaves_the_case_open(self):
        # the healer @d is the lowest unit (20 HP); whether she counts as a candidate is not stated
        trial = self.heal([90, 40, 80], target=1, extra=[self.snapshot("@d", 20, hero="H_DiAoNiSuoSi")])
        self.assertEqual((trial["outcome"], trial["reason"]),
                         ("ambiguous", "the caster counting as a candidate is not stated"))

    def test_target_that_is_lowest_with_or_without_the_caster_is_confirmed(self):
        trial = self.heal([90, 40, 80], target=1, extra=[self.snapshot("@a1", 15)])
        self.assertEqual(trial["outcome"], "confirmed")

    def test_hp_change_in_the_same_tick_keeps_the_case_open(self):
        hit = {"kind": "HIT_APPLIED", "dst_instance": "@a0", "before": "90", "after": "20", "ms": "5000"}
        trial = self.heal([90, 40, 80], target=1, extra=[hit])
        self.assertEqual(trial["reason"], "HP changed in the same tick: order of events not recorded")

    def test_hephaestus_rule_reads_its_own_skill(self):
        trial = self.heal([90, 40, 80], target=1, rule="hephaestus.heal_target_lowest_hp_ratio.v1")
        self.assertEqual(trial["outcome"], "confirmed")

    def caishen(self, before, maximum=100):
        rows = [lineup("H_CaiShen", "@c"), lineup("M_Ally", "@a"),
                {"kind": "HEAL", "src": "H_CaiShen", "src_instance": "@c", "src_camp": "1", "dst_camp": "1",
                 "dst_instance": "@a", "skill": "400224", "heal_type": "hp", "before": before,
                 "after": "99", "max_hp": str(maximum), "ms": "5000"}]
        self.runs += 1
        root = self.root / f"run{self.runs}"
        write_capture(root / "session_test/01_stage_5229", "ingot", rows)
        return next(iter_battles([root]))["opportunities"]["caishen.ingot_heal_below_half_hp.v1"][-1]

    def test_ingot_heal_below_half_hp_is_confirmed(self):
        self.assertEqual(self.caishen("49")["outcome"], "confirmed")

    def test_ingot_heal_at_or_above_half_hp_fails(self):
        self.assertEqual(self.caishen("50")["outcome"], "failed")

    def test_ingot_heal_without_hp_is_unobservable(self):
        self.assertEqual(self.caishen("nil")["outcome"], "unobservable")

    def venus(self, lost, cooldown, hit, maximum=100, after=70, threshold=50):
        state = f"cdTime:{cooldown},cdTimeLength:16384,hpRate:204,invincibleBuffId:30156101,lostHp:{lost},lostMaxHp:{threshold}"
        rows = [lineup("H_WeiNaSi", "@v"), {"kind": "COMBATANT_SNAPSHOT", "hero": "H_WeiNaSi", "instance": "@v",
                                           "camp": "1", "CurHp": str(maximum), "Hp": str(maximum), "ms": "500"},
                {"kind": "FEATURE_ENTER", "hero": "H_WeiNaSi", "feature": "H_WeiNaSi_skill0_Model", "instance": "@v",
                 "camp": "1", "self_state": state, "ms": "4000"},
                {"kind": "DAMAGE", "dst_instance": "@v", "dst_camp": "1", "out": str(hit), "ms": "5000"},
                {"kind": "HIT_APPLIED", "dst_instance": "@v", "dst_camp": "1", "before": "100", "after": str(after), "ms": "5000"},
                {"kind": "BUFF_ADD", "src": "H_WeiNaSi", "dst": "H_WeiNaSi", "via": "data", "id": "30156101",
                 "src_instance": "@v", "dst_instance": "@v", "src_camp": "1", "dst_camp": "1", "ms": "5000"}]
        self.runs += 1
        root = self.root / f"run{self.runs}"
        write_capture(root / "session_test/01_stage_5229", "venus", rows)
        return next(iter_battles([root]))["opportunities"]["venus.inviolable_trigger_conditions.v1"][-1]

    def test_inviolable_with_ready_cooldown_and_threshold_reached_is_confirmed(self):
        self.assertEqual(self.venus(lost=20, cooldown=0, hit=40)["outcome"], "confirmed")

    def test_inviolable_during_cooldown_at_high_hp_fails(self):
        trial = self.venus(lost=20, cooldown=9000, hit=40)
        self.assertEqual((trial["outcome"], trial["reason"]), ("failed", "cooldown still running"))

    def test_inviolable_below_forty_percent_hp_stays_open_for_the_relic_trigger(self):
        self.assertEqual(self.venus(lost=0, cooldown=9000, hit=10, after=30)["outcome"], "ambiguous")

    def test_inviolable_counter_below_threshold_fails(self):
        trial = self.venus(lost=0, cooldown=0, hit=10)
        self.assertEqual((trial["outcome"], trial["reason"]), ("failed", "counter below threshold"))

    def venus_share(self, rule, row):
        rows = [lineup("H_WeiNaSi", "@v"), {"kind": "COMBATANT_SNAPSHOT", "hero": "H_WeiNaSi", "instance": "@v",
                                           "camp": "1", "CurHp": "100", "Hp": "100", "ms": "500"},
                dict(row, src="H_WeiNaSi", dst="H_WeiNaSi", src_instance="@v", dst_instance="@v",
                     src_camp="1", dst_camp="1", ms="5000")]
        self.runs += 1
        root = self.root / f"run{self.runs}"
        write_capture(root / "session_test/01_stage_5229", "venus", rows)
        return next(iter_battles([root]))["opportunities"][rule][-1]

    def buff(self, buff_id, value, via="data"):
        return {"kind": "BUFF_ADD", "id": buff_id, "value": str(value), "via": via}

    def test_sanctuary_shield_at_the_stated_share_is_confirmed(self):
        self.assertEqual(self.venus_share("venus.sanctuary_shield_share.v1", self.buff("30153401", 11))["outcome"], "confirmed")

    def test_morning_star_shield_at_another_share_fails_with_the_measured_share(self):
        trial = self.venus_share("venus.morning_star_shield_share.v1", self.buff("30151201", 25))
        self.assertEqual((trial["outcome"], trial["details"]["share_percent"]), ("failed", 25.0))

    def adoration(self, marked_atk, other_atk):
        def enemy(instance, atk):
            return {"kind": "COMBATANT_SNAPSHOT", "hero": "M_Enemy", "instance": instance, "camp": "-1",
                    "Atk": str(atk), "CurHp": "10", "Hp": "10", "ms": "0"}
        mark = {"kind": "BUFF_ADD", "id": "30152101", "src": "H_WeiNaSi", "src_instance": "@v", "src_camp": "1",
                "dst": "M_Enemy", "dst_instance": "@e1", "dst_camp": "-1", "ms": "0"}
        # The marker row comes before the snapshots, as in the recordings.
        rows = [lineup("H_WeiNaSi", "@v"), mark, enemy("@e1", marked_atk), enemy("@e2", other_atk)]
        self.runs += 1
        root = self.root / f"run{self.runs}"
        write_capture(root / "session_test/01_stage_5229", "venus", rows)
        return next(iter_battles([root]))["opportunities"]["venus.adoration_target_highest_atk.v1"][-1]

    def test_adoration_on_the_highest_atk_enemy_is_confirmed(self):
        self.assertEqual(self.adoration(200, 100)["outcome"], "confirmed")

    def test_adoration_on_a_weaker_enemy_fails(self):
        self.assertEqual(self.adoration(100, 200)["outcome"], "failed")

    def test_adoration_with_equal_highest_atk_stays_open(self):
        self.assertEqual(self.adoration(200, 200)["outcome"], "ambiguous")

    def test_regeneration_that_reached_max_hp_is_not_eligible(self):
        heal = {"kind": "HEAL", "skill": "301524", "heal_type": "fix", "before": "95", "effective": "5", "after": "100",
                "max_hp": "100"}
        self.assertEqual(self.venus_share("venus.morning_star_regen_share.v1", heal)["outcome"], "ineligible")

    def test_uncapped_regeneration_is_measured_against_the_stated_share(self):
        heal = {"kind": "HEAL", "skill": "301524", "heal_type": "fix", "before": "50", "effective": "12", "after": "62",
                "max_hp": "100"}
        self.assertEqual(self.venus_share("venus.morning_star_regen_share.v1", heal)["outcome"], "confirmed")


class DeclaredMechanicsTests(unittest.TestCase):
    """Every bound skill has reviewed properties that match its current text."""

    def test_every_binding_is_reviewed_against_the_current_skill_text(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        initialize(db)
        consolidate(db, {"schema_version": 2, "battles": []})
        catalog = json.loads((ROOT / "scripts/combat_knowledge/rules.json").read_text())
        for hero in ("dionysus", "caishen", "hephaestus"):
            self.assertIn(hero, catalog["bindings"])
        for hero, (_, mechanic) in catalog["bindings"].items():
            body = json.loads(db.execute("SELECT r.body FROM revision r JOIN current c ON c.claim=r.claim AND c.hash=r.hash "
                                         "WHERE r.claim=?", (f"{hero}.{mechanic}",)).fetchone()[0])
            self.assertTrue(body["binding_reviewed"], hero)


class KnowledgeStoreTests(unittest.TestCase):
    def test_reimport_is_idempotent_and_guide_renders_declared_claims(self):
        db = sqlite3.connect(":memory:")
        self.addCleanup(db.close)
        initialize(db)
        report = {"schema_version": 2, "battles": []}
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
        report = {"schema_version": 2, "battles": []}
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


class ObservedValueTests(unittest.TestCase):
    def rule(self):
        return {"hero": "venus", "mechanic": "m", "question": "q", "eligibility": "e", "outcome": "o",
                "observed_value": {"detail": "share_percent", "unit": "percent of max HP", "decimals": 1}}

    def battle(self, key, trials):
        context = {"mode": "stage", "stage": "1", "client_build": "b"}
        return {"capture_id": key, "source_sha256": key, "context": context,
                "opportunities": {"r": [dict(t, file="f", line=1, reason=None) for t in trials]}}

    def test_decided_values_are_tallied_and_other_outcomes_are_left_out(self):
        from scripts.combat_knowledge.store import aggregate
        trials = [
            {"outcome": "failed", "details": {"share_percent": 25.04}},
            {"outcome": "failed", "details": {"share_percent": 25.01}},
            {"outcome": "confirmed", "details": {"share_percent": 30.0}},
            {"outcome": "ineligible", "details": {"share_percent": 99.0}},
        ]
        body = aggregate("r", self.rule(), [self.battle("a", trials)])
        observed = body["observed_value"]
        self.assertEqual(observed["values"], [{"value": 25.0, "count": 2}, {"value": 30.0, "count": 1}])
        self.assertEqual(observed["distinct"], 2)

    def test_rules_without_the_setting_carry_no_observed_value(self):
        from scripts.combat_knowledge.store import aggregate
        rule = self.rule()
        del rule["observed_value"]
        body = aggregate("r", rule, [self.battle("a", [{"outcome": "confirmed", "details": {}}])])
        self.assertNotIn("observed_value", body)
