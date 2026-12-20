import random
import unittest

from solver import REST, guards_needed, plan

POSTS = [{"name": f"P{i}", "exposure": e} for i, e in enumerate([3, 3, 2, 2, 1])]
TEAM = ["A", "B", "C", "D", "E", "F"]
COLD = [7.0] * 20


def check_shape(case, result, guards, posts):
    for s in result["slots"]:
        held = [p for p in s["duty"].values() if isinstance(p, int)]
        case.assertEqual(len(held), len(set(held)), "two guards on one post")
        case.assertEqual(sorted(held + s["unmanned"]), list(range(len(posts))))


class SolverTest(unittest.TestCase):
    def test_full_team_covers_and_rests(self):
        r = plan(TEAM, POSTS, COLD)
        check_shape(self, r, TEAM, POSTS)
        self.assertEqual(r["problems"], [])
        for g in TEAM:
            run = 0
            for s in r["slots"]:
                run = 0 if s["duty"][g] is REST else run + 1
                self.assertLessEqual(run, 5)

    def test_night_turning_cold_is_planned_for(self):
        for low in range(0, 19):
            temps = [low + 6 * max(0, 1 - i / 18) for i in range(20)]
            self.assertEqual(plan(TEAM, POSTS, temps)["problems"], [], low)

    def test_cold_duty_evens_out_over_a_week(self):
        load, one_night = {}, plan(TEAM, POSTS, COLD)["load"].values()
        for _ in range(14):
            load = plan(TEAM, POSTS, COLD, start_load=load)["load"]
            self.assertLessEqual(max(load.values()) - min(load.values()),
                                 max(one_night) - min(one_night))

    def test_absence_keeps_the_past_and_reports_shortage(self):
        before = plan(TEAM, POSTS, COLD)
        after = plan(TEAM, POSTS, COLD, absent={"C": 8})
        check_shape(self, after, TEAM, POSTS)
        self.assertEqual(before["slots"][:8], after["slots"][:8])
        self.assertTrue(all(s["duty"]["C"] == "absent" for s in after["slots"][8:]))
        self.assertEqual([p["kind"] for p in after["problems"]], ["no_rest"])
        self.assertEqual(after["problems"][0]["extra"], 1)

    def test_too_few_guards_leaves_low_priority_post(self):
        r = plan(TEAM[:4], POSTS, COLD)
        check_shape(self, r, TEAM[:4], POSTS)
        self.assertIn("unmanned", [p["kind"] for p in r["problems"]])
        self.assertEqual(r["slots"][0]["unmanned"], [4])

    def test_short_team_can_choose_an_empty_post_over_missed_rest(self):
        r = plan(TEAM, POSTS, COLD, {"allow_gap": 1}, absent={"C": 8})
        check_shape(self, r, TEAM, POSTS)
        self.assertEqual([p["kind"] for p in r["problems"]], ["unmanned"])
        # Permission is conditional. Keep the optional post staffed when possible.
        gaps = [s["unmanned"] for s in r["slots"][8:]]
        self.assertTrue(all(g in ([], [4]) for g in gaps))
        self.assertIn([], gaps)
        self.assertIn([4], gaps)

    def test_repair_changes_no_more_than_rebuilding(self):
        rng = random.Random(2)
        for _ in range(60):
            gap = rng.randint(0, 1)
            gone = {rng.choice(TEAM): rng.randint(0, 19)}
            r = plan(TEAM, POSTS, COLD, {"allow_gap": gap}, absent=gone)
            check_shape(self, r, TEAM, POSTS)
            start = next(iter(gone.values()))
            self.assertEqual(r["before"][:start], r["slots"][:start])
            if gap:
                self.assertNotIn("no_rest", [p["kind"] for p in r["problems"]])

    def test_guards_needed(self):
        self.assertEqual(guards_needed(POSTS, 5), 6)
        self.assertEqual(guards_needed(POSTS, 3), 7)

    def test_random_teams_meet_limit_when_big_enough(self):
        rng = random.Random(1)
        for _ in range(300):
            posts = [{"name": str(i), "exposure": rng.randint(1, 3)}
                     for i in range(rng.randint(1, 8))]
            limit = rng.randint(2, 8)
            guards = [str(i) for i in range(guards_needed(posts, limit) + rng.randint(0, 2))]
            drop = rng.randint(0, 23)
            temps = [15.0] * drop + [5.0] * (24 - drop)
            r = plan(guards, posts, temps, {"cold_limit": limit, "mild_limit": limit + rng.randint(0, 4)})
            check_shape(self, r, guards, posts)
            self.assertEqual(r["problems"], [], (len(posts), len(guards), limit))


if __name__ == "__main__":
    unittest.main()
