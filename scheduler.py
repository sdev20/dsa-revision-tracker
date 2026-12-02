"""Daily DSA revision picker for Notion.

Every morning, picks PER_DAY solved problems at random (no fixed schedule, runs
forever). Harder problems are repeated more often:

    weight = DIFFICULTY_WEIGHT[difficulty] x (HINT_BOOST if Needed Hint else 1)

Your workflow:
  1. Open the "Today's Revision" view (Review Date <= today, Reviewed unticked).
  2. Revise each problem, tick "Reviewed" (optionally set Result: Solo/Hint/Failed;
     Hint or Failed also flags the problem as Needed Hint).
  3. Next morning the scheduler logs it to DSA Review History and picks a new queue.
     Anything you skipped is dropped and can be picked again later.
"""
import os
import random
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

PER_DAY = 3                    # problems in the daily queue
COOLDOWN_DAYS = 2              # skip anything reviewed within this many days
DIFFICULTY_WEIGHT = {"Easy": 1, "Medium": 2, "Hard": 4}
HINT_BOOST = 2                 # extra multiplier for Needed Hint problems (set 1 to disable)

# LeetCode difficulty by problem number, used to fill the Difficulty column.
EASY = {1, 20, 21, 27, 35, 70, 94, 100, 104, 110, 121, 141, 144, 160, 203, 206, 217,
        225, 232, 234, 242, 283, 303, 344, 349, 392, 496, 509, 543, 643, 704, 724,
        733, 876, 933, 1046, 1342, 1480, 1929, 1971, 26, 703, 125}
HARD = {23, 51, 76, 84, 239, 295, 297, 480}
MEDIUM = {3, 11, 15, 22, 33, 34, 39, 45, 46, 47, 49, 55, 56, 62, 77, 78, 79, 90, 92,
          98, 102, 105, 128, 133, 142, 143, 148, 150, 155, 179, 189, 198, 199, 200,
          207, 208, 209, 210, 211, 215, 230, 236, 238, 300, 322, 347, 373, 416, 424,
          435, 547, 560, 567, 707, 739, 743, 875, 912, 994, 1011, 1091, 1143, 1219}
DIFFICULTY_BY_LC = {**{n: "Easy" for n in EASY}, **{n: "Medium" for n in MEDIUM},
                    **{n: "Hard" for n in HARD}}


def weight(r):
    w = DIFFICULTY_WEIGHT.get(r["difficulty"], DIFFICULTY_WEIGHT["Medium"])
    return w * (HINT_BOOST if r["hint"] else 1)


def weighted_sample(items, weights, k, rng=random):
    pool, chosen = list(zip(items, weights)), []
    for _ in range(min(k, len(pool))):
        r = rng.uniform(0, sum(w for _, w in pool))
        upto = 0
        for i, (item, w) in enumerate(pool):
            upto += w
            if upto >= r:
                chosen.append(item)
                pool.pop(i)
                break
    return chosen


def plan(rows, today, rng=random):
    """Pure function. rows: parsed problem dicts (mutated to the new state).
    Returns (updates {id: {field: value}}, history [dict])."""
    updates, history = {}, []

    def upd(r, **kw):
        r.update(kw)
        updates.setdefault(r["id"], {}).update(kw)

    rows = [r for r in rows if r["done"] and r.get("lc", True)]  # review-day rows have no LC #

    # 1. Log reviews you ticked since the last run.
    for r in rows:
        if not r["reviewed"]:
            continue
        result = r["result"] or "Solo"
        history.append({"id": r["id"], "name": r["name"],
                        "date": r["review_date"] or today, "result": result})
        kw = dict(review_date=None, last_reviewed=today, reviewed=False, result=None)
        if result in ("Hint", "Failed"):
            kw["hint"] = True       # needed help again: repeat it more often
        upd(r, **kw)

    # 2. Queue items you never ticked expire.
    for r in rows:
        if r["review_date"] and r["review_date"] < today:
            upd(r, review_date=None)

    # 3. Fill today's queue (idempotent for same-day re-runs).
    have = sum(1 for r in rows if r["review_date"] == today)
    cutoff = today - timedelta(days=COOLDOWN_DAYS)
    pool = [r for r in rows if r["review_date"] is None
            and not (r["last_reviewed"] and r["last_reviewed"] >= cutoff)]
    for r in weighted_sample(pool, [weight(r) for r in pool], max(0, PER_DAY - have), rng):
        upd(r, review_date=today)

    return updates, history


# ---------------------------------------------------------------- Notion I/O
def _d(prop):
    s = ((prop or {}).get("date") or {}).get("start")
    return date.fromisoformat(s[:10]) if s else None


def parse(page):
    p = page["properties"]
    lc = p["LC #"]["number"]
    return {
        "id": page["id"],
        "name": "".join(t["plain_text"] for t in p["Problem"]["title"]),
        "done": p["Done"]["checkbox"], "hint": p["Needed Hint"]["checkbox"],
        "reviewed": p["Reviewed"]["checkbox"],
        "result": (p["Result"]["select"] or {}).get("name"),
        "difficulty": (p["Difficulty"]["select"] or {}).get("name")
                      or (DIFFICULTY_BY_LC.get(int(lc)) if lc else None),
        "has_difficulty": bool((p["Difficulty"]["select"] or {}).get("name")),
        "lc": int(lc) if lc else None,
        "review_date": _d(p["Review Date"]), "last_reviewed": _d(p["Last Reviewed"]),
    }


def _date(d):
    return {"date": {"start": d.isoformat()} if d else None}


def to_props(fields):
    out = {}
    for k, v in fields.items():
        if k == "hint":
            out["Needed Hint"] = {"checkbox": v}
        elif k == "reviewed":
            out["Reviewed"] = {"checkbox": v}
        elif k == "result":
            out["Result"] = {"select": {"name": v} if v else None}
        elif k == "review_date":
            out["Review Date"] = _date(v)
        elif k == "last_reviewed":
            out["Last Reviewed"] = _date(v)
    return out


def main():
    import requests

    token = os.environ["NOTION_TOKEN"]
    db_id = os.environ["DATABASE_ID"]
    hist_id = os.environ["HISTORY_DATABASE_ID"]
    tz = os.environ.get("TZ_NAME") or "America/Los_Angeles"
    api = "https://api.notion.com/v1"
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json",
               "Notion-Version": "2022-06-28"}

    def call(method, path, body):
        resp = requests.request(method, f"{api}{path}", headers=headers, json=body, timeout=30)
        resp.raise_for_status()
        return resp.json()

    pages, cursor = [], None
    while True:
        data = call("POST", f"/databases/{db_id}/query",
                    {"start_cursor": cursor} if cursor else {})
        pages += data["results"]
        if not data.get("has_more"):
            break
        cursor = data["next_cursor"]

    rows = [parse(p) for p in pages]

    # One-time backfill of the Difficulty column from the built-in table.
    filled = 0
    for r in rows:
        if not r["has_difficulty"] and r["difficulty"]:
            call("PATCH", f"/pages/{r['id']}",
                 {"properties": {"Difficulty": {"select": {"name": r["difficulty"]}}}})
            filled += 1
    if filled:
        print(f"Filled Difficulty on {filled} problems.")

    today = datetime.now(ZoneInfo(tz)).date()
    updates, history = plan(rows, today)

    for h in history:  # log first, so a failed run can't lose a review
        call("POST", "/pages", {"parent": {"database_id": hist_id}, "properties": {
            "Review": {"title": [{"text": {"content": f"{h['name']} - {h['date']}"}}]},
            "Problem": {"relation": [{"id": h["id"]}]},
            "Date": _date(h["date"]),
            "Result": {"select": {"name": h["result"]}},
        }})
        print(f"Logged review: {h['name']} ({h['result']})")

    for page_id, fields in updates.items():
        call("PATCH", f"/pages/{page_id}", {"properties": to_props(fields)})
    print(f"{today}: {len(history)} reviews logged, {len(updates)} rows updated.")


if __name__ == "__main__":
    main()
