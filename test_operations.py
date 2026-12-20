"""Regression checks for the shift desk, including requests sent by the UI."""
import json
import unittest
from lambda_function import handler
from solver import plan

TEAM = list("ABCDEFG")
POSTS = [{"name": name, "mandatory": i != 1, "exposure": e}
         for i, (name, e) in enumerate(zip(["Gate", "Lobby", "Parking", "Walk", "Exit"],
                                            [3, 1, 2, 2, 3]))]
TEMPS = [round(8 + 6 * max(0, 1 - i/18), 1) for i in range(20)]


def request(status=200, **params):
    data = dict(guards=TEAM, posts=POSTS, temps=TEMPS)
    data.update(params)
    result = handler({"requestContext": {"http": {"method": "POST"}}, "body": json.dumps(data)})
    if result["statusCode"] != status:
        raise AssertionError(result["body"])
    return json.loads(result["body"])


class OperationsTest(unittest.TestCase):
    def test_rotation_without_fake_breaks(self):
        r = request(guards=TEAM[:5])
        for guard in TEAM[:5]:
            self.assertEqual({s["duty"][guard] for s in r["slots"]}, set(range(5)))
        self.assertTrue(all(not s["unmanned"] for s in r["slots"]))
        self.assertEqual(set(r["slots"][-1]["over"]), set(TEAM[:5]))
        self.assertEqual(r["slots"][0]["duty"], r["slots"][3]["duty"])
        self.assertNotEqual(r["slots"][0]["duty"], r["slots"][4]["duty"])

    def test_rotation_can_be_disabled(self):
        slots = request(guards=TEAM[:5], rules={"rotation": 0})["slots"]
        self.assertTrue(all(s["duty"] == slots[0]["duty"] for s in slots))

    def test_required_posts_first_even_when_listed_last(self):
        for gap in [0, 1]:
            slots = request(guards=TEAM[:4], rules={"allow_gap": gap})["slots"]
            self.assertTrue(all(s["unmanned"] == [1] for s in slots))
        shortage = request(guards=TEAM[:3], rules={"allow_gap": 1})["problems"][0]
        self.assertEqual(shortage["mandatory"], ["Exit"])

    def test_optional_only_when_due(self):
        slots = request(guards=TEAM[:5], rules={"allow_gap": 1})["slots"]
        self.assertFalse(any(s["over"] for s in slots))
        self.assertTrue(any(s["unmanned"] for s in slots))
        self.assertTrue(all(s["unmanned"] in ([], [1]) for s in slots))
        self.assertFalse(slots[0]["unmanned"])

    def test_last_break_guard_leaves_no_gap_needed(self):
        # An approved plan with D due for the last break, whatever order the
        # planner would generate for a brand-new shift.
        slots = request(guards=TEAM[:6])["slots"]
        off = next(g for g, p in slots[-1]["duty"].items() if p is None)
        for s in slots:
            duty = s["duty"]
            duty["D"], duty[off] = duty[off], duty["D"]
        r = request(guards=TEAM[:6], previous=slots, locked=19, absent={"D": 19}, rules={"allow_gap": 1})
        self.assertEqual(r["slots"][:19], slots[:19])
        self.assertFalse(r["problems"])

    def test_original_0530_regression(self):
        # Original 8 C example, before early rests were redistributed.
        rows = ["0000.11111.22222.333", "11111.22222.33333.44",
                "222222.33333.44444.0", "3333333.44444.00000.",
                "44444444.00000.11111", "....00000.11111.2222"]
        prev = [{"duty": {g: None if v == "." else int(v)
                          for g, v in zip(TEAM, column)}} for column in zip(*rows)]
        posts = [POSTS[i] for i in [0, 4, 2, 3, 1]]
        for gap in [0, 1]:
            r = request(guards=TEAM[:6], posts=posts, previous=prev, locked=19,
                        absent={"D": 19}, rules={"allow_gap": gap})
            self.assertFalse(r["problems"])
            self.assertEqual([s["duty"] for s in r["slots"][:19]], [s["duty"] for s in prev[:19]])

    def test_repairs_use_accepted_history(self):
        old = request(absent={"A": 8})["slots"]
        for supplied in [dict(previous=old, locked=12), {}]:
            new = request(absent={"A": 8, "B": 12}, **supplied)["slots"]
            self.assertEqual(old[:12], new[:12])
            self.assertTrue(all(s["duty"]["B"] == "absent" for s in new[12:]))
        request(400, previous=old, locked=12, absent={"A": 8, "B": 10})

    def test_weather_inputs(self):
        weather = [dict(feels=f, rain=r, wind=18) for f, r in [(12, 0), (9, 0), (12, 1)]]
        for wet, expected in [(1, [8, 5, 5]), (0, [8, 5, 8])]:
            r = request(temps=[12]*3, weather=weather, rules={"wet_cold": wet})
            self.assertEqual([s["limit"] for s in r["slots"]], expected)

    def test_reject_malformed_data(self):
        request(400, temps=[float("nan")])
        request(400, guards=["John", "john"])
        request(400, rules={"rotation": -1})
        request(400, rules={"cold_limit": 9, "mild_limit": 8})
        request(400, weather=[])
        request(400, previous=[{"duty": dict.fromkeys(TEAM, 0)}]*20, locked=1)

    def test_balanced_rest_time(self):
        r = plan(TEAM[:6], POSTS, TEMPS)
        breaks = [sum(s["duty"][g] is None for s in r["slots"]) for g in TEAM[:6]]
        self.assertLessEqual(max(breaks)-min(breaks), 1)

    def test_all_absent(self):
        r = request(absent=dict.fromkeys(TEAM, 0))
        self.assertTrue(all(len(s["unmanned"]) == 5 for s in r["slots"]))
