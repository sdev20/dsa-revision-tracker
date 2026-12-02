"""Print the daily-reminder prompt for a Claude scheduled task.

    python render_reminder_prompt.py                       # defaults
    python render_reminder_prompt.py --tz Europe/London --db-name "My DSA Tracker"

Paste the output into the prompt box of a new Claude scheduled task (see README).
"""
import argparse
from pathlib import Path

ROOT = Path(__file__).parent


def render(db_name="DSA Problems (75-Day Tracker)", tz="America/Los_Angeles"):
    text = (ROOT / "prompts" / "daily-reminder.md").read_text()
    return text.replace("{{DB_NAME}}", db_name).replace("{{TIMEZONE}}", tz)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--db-name", default="DSA Problems (75-Day Tracker)")
    ap.add_argument("--tz", default="America/Los_Angeles")
    a = ap.parse_args()
    print(render(a.db_name, a.tz))
