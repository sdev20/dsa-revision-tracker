"""One-time setup: create the two Notion databases and load the 75-day plan.

Creates, under a Notion page you choose:
  * "DSA Problems (75-Day Tracker)"  - one row per problem and per review/practice day (data/plan.csv)
  * "DSA Review History"             - one row per revision, related to the problem

Usage:
    export NOTION_TOKEN=secret_...          # internal integration token
    export PARENT_PAGE_ID=<page id or url>  # page shared with that integration
    python setup_notion.py                  # create + load
    python setup_notion.py --dry-run        # print what would happen, no network

Safe to re-run: database ids are saved to .notion-ids.json and rows already
present (matched by title) are skipped, so a failed load can simply be resumed.
"""
import argparse
import csv
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent
API = "https://api.notion.com/v1"
VERSION = "2022-06-28"
IDS_FILE = ROOT / ".notion-ids.json"
PROBLEMS_TITLE = "DSA Problems (75-Day Tracker)"
HISTORY_TITLE = "DSA Review History"

TOPICS = [
    ("Foundations", "gray"), ("Arrays/Strings/Hashing", "blue"),
    ("Two Pointers & Sliding Window", "green"), ("Linked Lists", "yellow"),
    ("Stacks & Queues", "orange"), ("Binary Search/Sorting/Intervals", "purple"),
    ("Backtracking", "pink"), ("Trees & BST", "brown"), ("Heaps & Tries", "red"),
    ("Graphs", "blue"), ("DP & Greedy", "green"),
    ("Company-Style Practice", "gray"), ("Final Sprint", "purple"),
]


def _select(*options):
    return {"select": {"options": [{"name": n, "color": c} for n, c in options]}}


def problems_schema():
    return {
        "Problem": {"title": {}},
        "LC #": {"number": {"format": "number"}},
        "Day": {"number": {"format": "number"}},
        "Topic": _select(*TOPICS),
        "Difficulty": _select(("Easy", "green"), ("Medium", "yellow"), ("Hard", "red")),
        "Link": {"url": {}},
        "Done": {"checkbox": {}},
        "Needed Hint": {"checkbox": {}},
        "Review Date": {"date": {}},
        "Last Reviewed": {"date": {}},
        "Reviewed": {"checkbox": {}},
        "Result": _select(("Solo", "green"), ("Hint", "yellow"), ("Failed", "red")),
    }


def history_schema(problems_db_id):
    return {
        "Review": {"title": {}},
        "Date": {"date": {}},
        "Result": _select(("Solo", "green"), ("Hint", "yellow"), ("Failed", "red")),
        # dual_property also adds the back-link column on the Problems database
        "Problem": {"relation": {"database_id": problems_db_id,
                                 "type": "dual_property", "dual_property": {}}},
    }


def normalize_page_id(value):
    """Accept a bare id, a dashed id, or a full notion.so URL."""
    value = re.sub(r"(?<=[0-9a-fA-F])-(?=[0-9a-fA-F]{4}-)", "", value)  # undash UUIDs
    value = re.sub(r"(?<=[0-9a-fA-F]{4})-(?=[0-9a-fA-F]{4}-|[0-9a-fA-F]{12})", "", value)
    m = re.findall(r"(?<![0-9a-fA-F])[0-9a-fA-F]{32}(?![0-9a-fA-F])", value)
    if not m:
        sys.exit(f"Could not find a Notion page id in: {value!r}")
    return m[-1].lower()


def load_problems(path=ROOT / "data" / "plan.csv"):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def row_title(row):
    """Problems are titled "<lc>. <name>"; review/practice days keep their own title."""
    if not row["lc"]:
        return row["title"]
    return f"{row['lc']}. {row['title']}" + (" (optional)" if row["optional"] else "")


def problem_properties(row):
    props = {
        "Problem": {"title": [{"text": {"content": row_title(row)}}]},
        "Day": {"number": int(row["day"])},
        "Topic": {"select": {"name": row["topic"]}},
    }
    if row["lc"]:  # review-day rows have no LC number, difficulty or link
        props["LC #"] = {"number": int(row["lc"])}
        props["Difficulty"] = {"select": {"name": row["difficulty"]}}
        props["Link"] = {"url": row["url"]}
    return props


class Notion:
    def __init__(self, token, session=None, sleep=time.sleep):
        import requests
        self.s = session or requests.Session()
        self.s.headers.update({"Authorization": f"Bearer {token}",
                               "Content-Type": "application/json",
                               "Notion-Version": VERSION})
        self.sleep = sleep

    def call(self, method, path, body=None):
        for attempt in range(6):
            r = self.s.request(method, f"{API}{path}", json=body, timeout=30)
            if r.status_code == 429:  # rate limited: honour Retry-After
                self.sleep(float(r.headers.get("Retry-After", 1)) + 0.1 * attempt)
                continue
            if not r.ok:
                sys.exit(f"Notion API error {r.status_code} on {method} {path}: {r.text}")
            return r.json()
        sys.exit(f"Notion kept rate-limiting {method} {path}; try again in a minute.")


def create_databases(api, parent_id):
    prob = api.call("POST", "/databases", {
        "parent": {"type": "page_id", "page_id": parent_id},
        "title": [{"text": {"content": PROBLEMS_TITLE}}],
        "properties": problems_schema()})
    hist = api.call("POST", "/databases", {
        "parent": {"type": "page_id", "page_id": parent_id},
        "title": [{"text": {"content": HISTORY_TITLE}}],
        "properties": history_schema(prob["id"])})
    # Rename the auto-created back-link on Problems to "Review History".
    back = next((n for n, p in api.call("GET", f"/databases/{prob['id']}")["properties"].items()
                 if p["type"] == "relation" and p["relation"]["database_id"].replace("-", "")
                 == hist["id"].replace("-", "")), None)
    if back and back != "Review History":
        api.call("PATCH", f"/databases/{prob['id']}",
                 {"properties": {back: {"name": "Review History"}}})
    return prob["id"], hist["id"]


def existing_titles(api, db_id):
    seen, cursor = set(), None
    while True:
        data = api.call("POST", f"/databases/{db_id}/query",
                        {"start_cursor": cursor} if cursor else {})
        for p in data["results"]:
            seen.add("".join(t["plain_text"] for t in p["properties"]["Problem"]["title"]))
        if not data.get("has_more"):
            return seen
        cursor = data["next_cursor"]


def load_rows(api, db_id, rows, pause=0.35):
    have = existing_titles(api, db_id)
    todo = [r for r in rows if row_title(r) not in have]
    for i, row in enumerate(todo, 1):
        api.call("POST", "/pages", {"parent": {"database_id": db_id},
                                    "properties": problem_properties(row)})
        if i % 20 == 0:
            print(f"  loaded {i}/{len(todo)}")
        api.sleep(pause)  # stay under Notion's ~3 requests/second average
    return len(todo), len(rows) - len(todo)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args(argv)
    rows = load_problems()

    if args.dry_run:
        print(f"Would create '{PROBLEMS_TITLE}' ({len(problems_schema())} columns) and "
              f"'{HISTORY_TITLE}', then load {len(rows)} rows (problems plus review days).")
        return 0

    token = os.environ.get("NOTION_TOKEN") or sys.exit("Set NOTION_TOKEN first.")
    api = Notion(token)
    if IDS_FILE.exists():
        ids = json.loads(IDS_FILE.read_text())
        print("Reusing databases from .notion-ids.json")
    else:
        parent = normalize_page_id(os.environ.get("PARENT_PAGE_ID")
                                   or sys.exit("Set PARENT_PAGE_ID first."))
        prob_id, hist_id = create_databases(api, parent)
        ids = {"DATABASE_ID": prob_id, "HISTORY_DATABASE_ID": hist_id}
        IDS_FILE.write_text(json.dumps(ids, indent=2))
        print("Created both databases.")

    loaded, skipped = load_rows(api, ids["DATABASE_ID"], rows)
    print(f"Loaded {loaded} rows ({skipped} already present).\n")
    print("Add these as GitHub Actions secrets (see README):")
    print(f"  DATABASE_ID={ids['DATABASE_ID']}")
    print(f"  HISTORY_DATABASE_ID={ids['HISTORY_DATABASE_ID']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
