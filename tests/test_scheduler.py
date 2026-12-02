import random
import unittest
from collections import Counter
from datetime import date, timedelta

import scheduler as s

TODAY = date(2026, 12, 2)


def row(i, difficulty="Medium", **kw):
    r = dict(id=f"p{i}", name=f"Problem {i}", done=True, hint=False, reviewed=False,
             result=None, difficulty=difficulty, review_date=None, last_reviewed=None)
    r.update(kw)
    return r


class PlanTests(unittest.TestCase):
    def test_picks_per_day_and_only_solved(self):
        rows = [row(i) for i in range(10)] + [row(99, done=False)]
        upd, hist = s.plan(rows, TODAY, random.Random(1))
        picked = [k for k, v in upd.items() if v.get("review_date") == TODAY]
        self.assertEqual(len(picked), s.PER_DAY)
        self.assertNotIn("p99", picked)
        self.assertEqual(hist, [])

    def test_review_day_rows_are_never_picked(self):
        rows = [row(i, lc=i + 1) for i in range(5)] + [row(50, lc=None), row(51, lc=None)]
        for seed in range(50):
            fresh = [dict(r, review_date=None) for r in rows]
            upd, _ = s.plan(fresh, TODAY, random.Random(seed))
            self.assertFalse({"p50", "p51"} & set(upd))

    def test_same_day_rerun_is_idempotent(self):
        rows = [row(i) for i in range(10)]
        s.plan(rows, TODAY, random.Random(1))          # mutates rows
        upd, hist = s.plan(rows, TODAY, random.Random(2))
        self.assertEqual((upd, hist), ({}, []))

    def test_reviewed_is_logged_and_cooled_down(self):
        rows = [row(i) for i in range(6)]
        rows[0].update(review_date=TODAY - timedelta(1), reviewed=True, result="Solo")
        upd, hist = s.plan(rows, TODAY, random.Random(3))
        self.assertEqual(hist[0]["id"], "p0")
        self.assertEqual(hist[0]["date"], TODAY - timedelta(1))
        self.assertEqual(upd["p0"]["last_reviewed"], TODAY)
        self.assertNotEqual(upd["p0"].get("review_date"), TODAY)  # cooldown

    def test_hint_or_failed_flags_needed_hint(self):
        for result in ("Hint", "Failed"):
            rows = [row(0, review_date=TODAY, reviewed=True, result=result)]
            upd, _ = s.plan(rows, TODAY, random.Random(0))
            self.assertTrue(upd["p0"]["hint"])
        rows = [row(0, review_date=TODAY, reviewed=True, result="Solo")]
        upd, _ = s.plan(rows, TODAY, random.Random(0))
        self.assertNotIn("hint", upd["p0"])

    def test_unticked_queue_expires(self):
        rows = [row(0, review_date=TODAY - timedelta(2))] + [row(i) for i in range(1, 5)]
        upd, hist = s.plan(rows, TODAY, random.Random(0))
        self.assertEqual(hist, [])
        self.assertIn(upd["p0"].get("review_date"), (None, TODAY))

    def test_weights_favor_hard_and_hints(self):
        self.assertEqual(s.weight(row(0, "Easy")), 1)
        self.assertEqual(s.weight(row(0, "Medium")), 2)
        self.assertEqual(s.weight(row(0, "Hard")), 4)
        self.assertEqual(s.weight(row(0, "Medium", hint=True)), 4)

    def test_hard_picked_more_often_than_easy(self):
        rng, c = random.Random(7), Counter()
        for _ in range(3000):
            rows = [row(0, "Easy"), row(1, "Medium"), row(2, "Hard")] + \
                   [row(i, "Medium") for i in range(3, 9)]
            upd, _ = s.plan(rows, TODAY, rng)
            for k, v in upd.items():
                if v.get("review_date") == TODAY:
                    c[k] += 1
        self.assertGreater(c["p2"], c["p1"])
        self.assertGreater(c["p1"], c["p0"])


if __name__ == "__main__":
    unittest.main()
