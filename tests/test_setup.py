import json
import re
import unittest
from pathlib import Path

import render_reminder_prompt as rp
import scheduler
import setup_notion as sn

ROOT = Path(__file__).parent.parent


class DatasetTests(unittest.TestCase):
    def setUp(self):
        self.all = sn.load_problems()
        self.rows = [r for r in self.all if r["lc"]]
        self.review = [r for r in self.all if not r["lc"]]

    def test_shape(self):
        self.assertEqual((len(self.rows), len(self.review), len(self.all)), (114, 19, 133))
        lcs = [r["lc"] for r in self.rows]
        self.assertEqual(len(lcs), len(set(lcs)), "duplicate LC numbers")
        titles = [sn.row_title(r) for r in self.all]
        self.assertEqual(len(titles), len(set(titles)), "duplicate titles break resume")
        topics = {t for t, _ in sn.TOPICS}
        for r in self.all:
            self.assertIn(r["topic"], topics)
            self.assertTrue(1 <= int(r["day"]) <= 75)
        for r in self.rows:
            self.assertIn(r["difficulty"], ("Easy", "Medium", "Hard"))
            self.assertRegex(r["url"], r"^https://leetcode\.com/problems/[a-z0-9-]+/$")

    def test_matches_scheduler_difficulty_table(self):
        for r in self.rows:
            self.assertEqual(scheduler.DIFFICULTY_BY_LC[int(r["lc"])], r["difficulty"], r["lc"])

    def test_review_rows_reference_real_problems_and_cover_the_tail(self):
        known = {int(r["lc"]) for r in self.rows}
        for r in self.review:
            for n in re.findall(r"(?:^|[ ,:])(\d{1,4}) [A-Z]", r["title"].split(":", 1)[1]):
                self.assertIn(int(n), known, r["title"])
        days = {int(r["day"]) for r in self.review}
        self.assertTrue({66, 67, 71, 72, 73, 74, 75} <= days)
        self.assertEqual(max(int(r["day"]) for r in self.all), 75)

    def test_review_rows_have_no_lc_difficulty_or_link(self):
        props = sn.problem_properties(self.review[0])
        self.assertEqual(set(props), {"Problem", "Day", "Topic"})

    def test_prompt_renders_with_no_placeholders(self):
        out = rp.render()
        self.assertNotRegex(out, r"\{\{.*\}\}")


class FakeResp:
    def __init__(self, data, status=200):
        self._d, self.status_code, self.ok, self.headers, self.text = data, status, status < 400, {}, ""

    def json(self):
        return self._d


class FakeSession:
    """Minimal in-memory Notion: records calls, answers the ones setup uses."""
    def __init__(self, preloaded=()):
        self.headers, self.calls, self.pages = {}, [], list(preloaded)

    def request(self, method, url, json=None, timeout=None):
        path = url.replace(sn.API, "")
        self.calls.append((method, path, json))
        if method == "POST" and path == "/databases":
            name = json["title"][0]["text"]["content"]
            return FakeResp({"id": "prob-id" if "Problems" in name else "hist-id"})
        if method == "GET" and path.startswith("/databases/"):
            return FakeResp({"properties": {"Related to Hist (Problem)": {
                "type": "relation", "relation": {"database_id": "hist-id"}}}})
        if method == "PATCH":
            return FakeResp({})
        if path.endswith("/query"):
            return FakeResp({"results": [{"properties": {"Problem": {"title": [
                {"plain_text": x}]}}} for x in self.pages], "has_more": False})
        if path == "/pages":
            self.pages.append(json["properties"]["Problem"]["title"][0]["text"]["content"])
            return FakeResp({})
        raise AssertionError(path)


class SetupFlowTests(unittest.TestCase):
    def api(self, session):
        return sn.Notion("t", session=session, sleep=lambda s: None)

    def test_create_and_load(self):
        sess = FakeSession()
        api = self.api(sess)
        prob, hist = sn.create_databases(api, "parent")
        self.assertEqual((prob, hist), ("prob-id", "hist-id"))
        rename = [c for c in sess.calls if c[0] == "PATCH"][0]
        self.assertEqual(rename[2], {"properties": {"Related to Hist (Problem)": {"name": "Review History"}}})
        loaded, skipped = sn.load_rows(api, prob, sn.load_problems(), pause=0)
        self.assertEqual((loaded, skipped), (133, 0))

    def test_resume_skips_existing(self):
        sess = FakeSession(preloaded=["1. Two Sum", "217. Contains Duplicate"])
        loaded, skipped = sn.load_rows(self.api(sess), "prob-id", sn.load_problems(), pause=0)
        self.assertEqual((loaded, skipped), (131, 2))

    def test_scheduler_can_parse_what_setup_writes(self):
        props = sn.problem_properties(sn.load_problems()[0])
        self.assertEqual(set(props), {"Problem", "LC #", "Day", "Topic", "Difficulty", "Link"})
        # every column the scheduler reads exists in the schema
        for col in ("Problem", "LC #", "Done", "Needed Hint", "Reviewed", "Result",
                    "Difficulty", "Review Date", "Last Reviewed"):
            self.assertIn(col, sn.problems_schema())
        for col in ("Review", "Problem", "Date", "Result"):
            self.assertIn(col, sn.history_schema("x"))

    def test_page_id_parsing(self):
        pid = "0123456789abcdef0123456789abcdef"
        self.assertEqual(sn.normalize_page_id(f"https://www.notion.so/My-Page-{pid}"), pid)
        self.assertEqual(sn.normalize_page_id("01234567-89ab-cdef-0123-456789abcdef"), pid)


if __name__ == "__main__":
    unittest.main()
