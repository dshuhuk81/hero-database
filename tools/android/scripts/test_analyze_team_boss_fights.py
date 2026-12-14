"""Offline tests for analyze_team_boss_fights.py: grouping by build, ranges, overlap verdicts."""
import unittest

import analyze_team_boss_fights as an


def fight(name, damage, heroes=(5005, 4005), evo=16, active=201300004, day=4, boss=2005):
    team = [{"heroGameId": h, "evolution": evo, "exclusiveEquipLevel": 10, "damageShare": 0.5} for h in heroes]
    return {"activeId": active, "day": day, "boss": {"heroGameId": boss}, "team": team, "totalDamageDisplayed": damage,
            "durationSeconds": 15.0, "_path": f"/x/{name}"}


class AnalyzeTests(unittest.TestCase):
    def test_same_build_is_grouped_with_median_and_range(self):
        fights = [fight("a", 100), fight("b", 300), fight("c", 200)]
        [group] = an.analyze(fights, {}, 3)
        [build] = group["builds"]
        self.assertEqual((build["fights"], build["damage"]), (3, {"median": 200, "min": 100, "max": 300}))
        self.assertTrue(build["enough"])

    def test_different_evolution_is_a_different_build(self):
        [group] = an.analyze([fight("a", 100), fight("b", 100, evo=17)], {}, 1)
        self.assertEqual(len(group["builds"]), 2)

    def test_overlapping_ranges_are_not_called_different(self):
        fights = [fight(f"a{i}", d) for i, d in enumerate((100, 300, 200))] + \
                 [fight(f"b{i}", d, heroes=(5005, 3012)) for i, d in enumerate((250, 400, 350))]
        [group] = an.analyze(fights, {}, 3)
        self.assertEqual(group["verdicts"], ["ranges overlap, difference not reliable"])

    def test_separated_ranges_and_too_few_fights(self):
        high = [fight(f"h{i}", d, heroes=(5005, 3012)) for i, d in enumerate((900, 950, 1000))]
        low = [fight(f"l{i}", d) for i, d in enumerate((100, 120, 140))]
        [group] = an.analyze(high + low, {}, 3)
        self.assertEqual(group["verdicts"], ["clearly better (ranges do not overlap)"])
        [group] = an.analyze(high + low[:1], {}, 3)
        self.assertEqual(group["verdicts"], ["too few fights to compare"])

    def test_berserk_level_from_ladder_and_raw_fallback(self):
        ladder = {(201300004, 4): [10, 20, 30]}
        [group] = an.analyze([fight("a", 25)], ladder, 1)
        self.assertEqual(group["builds"][0]["berserk"], {"min": 2, "max": 2})
        raw = {"totalDamage": 2048}
        self.assertEqual(an.displayed(raw), 2)


if __name__ == "__main__":
    unittest.main()
