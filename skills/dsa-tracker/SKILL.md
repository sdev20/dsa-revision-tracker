---
name: dsa-tracker
description: Update and query a Notion DSA problem tracker (75-day plan with daily random revision). Use when the user says they solved a problem, needed a hint, finished today's revision, or asks what to revise or solve today.
---

# DSA tracker

Manages the Notion database "DSA Problems (75-Day Tracker)" so the user never edits Notion by hand. A daily GitHub Action picks the revision problems; this skill only records what the user did and answers questions.

Requires the Notion connector. Find the database by searching Notion for "DSA Problems (75-Day Tracker)" and fetching it to get its data source. If it is not found, tell the user to run `setup_notion.py` from the repo and share the page with the connector.

## Columns
Problem, LC #, Day, Topic, Difficulty, Link, Done, Needed Hint, Reviewed, Result (Solo / Hint / Failed), Review Date, Last Reviewed, Review History (relation).

## What you may change
Only these, and only when the user says so:
- **Solved a problem** (or finished a review or practice day): tick Done. If they needed a hint or looked at the solution, also tick Needed Hint.
- **Finished a revision problem**: tick Reviewed, and set Result to Solo, Hint or Failed if they say how it went (default: leave Result empty, which counts as Solo).
- **Corrections**: untick Done / Needed Hint if the user says they marked the wrong problem.

Never edit Review Date, Last Reviewed, or the Review History database. The morning scheduler owns those, and it logs history from the Reviewed tick.

Match problems by LC number or name. If a name is ambiguous (for example "Subsets" vs "Subsets II"), ask. Confirm what you changed in one line, for example "Marked 560 Subarray Sum Equals K as solved with a hint."

## Questions you can answer
- **"What do I do today?"** (or similar): answer both parts in one short reply. First today's revision (below), then the next unfinished plan day (below). Format: a one-line date header, "Revision (N)" with each problem and link, then "Next up (Day D)" with the unfinished items and links. If a section is empty, say so in one line.
- **Today's revision**: rows with Review Date <= today and Reviewed unchecked. Show difficulty, a hint marker, and the Link. If none, say the morning job may not have run, or that revision is done if rows dated today are already Reviewed. Never pick revision problems yourself.
- **What to solve next**: the unchecked rows (Done unchecked) with the smallest Day; list all of that day's rows. If none are unchecked, the plan is complete and only revision remains.
- **Current plan day**: the smallest Day that still has an unchecked row. It does not advance with the calendar.
- **Progress**: count of Done rows out of the total, and which days are complete.
- **Review and practice days**: some plan days are rows without an LC # (for example "Day 12 Review: re-solve 1 Two Sum, 238 ..."). Treat them like problems: tick Done when the user says they finished that day's review. They are never part of the random revision queue.

## Style
Short, plain replies. Link each problem. No coaching unless asked.
